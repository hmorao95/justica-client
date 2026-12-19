"""Exception types raised by the :mod:`justica` package."""

from __future__ import annotations


class JusticaError(Exception):
    """Base class for all errors raised by this package."""


class JusticaHTTPError(JusticaError):
    """Raised when the API answers with an error status (400 or more)."""

    def __init__(self, status_code: int, url: str, message: str = "") -> None:
        """Store the request's context alongside the readable message.

        Args:
            status_code: HTTP status code returned by the API.
            url: The URL that failed, without its query.
            message: The API's explanation, if it gave one.
        """
        # Kept as attributes so callers can branch on them without parsing
        # the formatted message.
        self.status_code = status_code
        self.url = url
        self.detail = message
        detail = f": {message}" if message else ""
        super().__init__(f"DGPJ request to {url} failed [{status_code}]{detail}")


class DatasetNotFoundError(JusticaError):
    """Raised when a dataset is unknown to the API."""

    def __init__(self, dataset_id: str) -> None:
        """Record the missing dataset id.

        Args:
            dataset_id: The dataset id the API did not find.
        """
        self.dataset_id = dataset_id
        super().__init__(
            f"Unknown DGPJ dataset: {dataset_id} "
            "(list the datasets with `justica datasets`)"
        )


class BlockedError(JusticaError):
    """Raised when the API answers with a web page instead of data.

    That is what a firewall block or a maintenance page looks like. The
    client does not try to get past it.
    """
