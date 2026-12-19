"""A typed Python wrapper for the Portuguese justice statistics API (DGPJ)."""

from __future__ import annotations

# Re-export the public surface so callers can do `from justica import
# JusticaClient` without reaching into the submodules.
from justica.client import API_ROOT, LANGUAGES, RATE_LIMIT, JusticaClient, Language
from justica.datasets import SHORTCUTS, Shortcut, resolve
from justica.exceptions import (
    BlockedError,
    DatasetNotFoundError,
    JusticaError,
    JusticaHTTPError,
)
from justica.models import DatasetInfo

# Keep in sync with [project.version] in pyproject.toml and CITATION.cff.
__version__ = "0.1.0"

# __all__ defines the supported API and what `from justica import *` exposes.
__all__ = [
    "API_ROOT",
    "LANGUAGES",
    "RATE_LIMIT",
    "SHORTCUTS",
    "BlockedError",
    "DatasetInfo",
    "DatasetNotFoundError",
    "JusticaClient",
    "JusticaError",
    "JusticaHTTPError",
    "Language",
    "Shortcut",
    "__version__",
    "resolve",
]
