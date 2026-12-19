"""Tests of the exception classes."""

from __future__ import annotations

from justica.exceptions import (
    BlockedError,
    DatasetNotFoundError,
    JusticaError,
    JusticaHTTPError,
)


def test_hierarchy():
    """Every package error derives from JusticaError."""
    for error in (JusticaHTTPError, DatasetNotFoundError, BlockedError):
        assert issubclass(error, JusticaError)


def test_http_error_message_and_attributes():
    """The status, URL and detail are kept; an empty detail adds no colon."""
    error = JusticaHTTPError(400, "https://example.org/x", "bad")
    assert (error.status_code, error.url, error.detail) == (
        400,
        "https://example.org/x",
        "bad",
    )
    assert str(error) == "DGPJ request to https://example.org/x failed [400]: bad"
    assert str(JusticaHTTPError(502, "https://example.org/x")).endswith("[502]")


def test_dataset_not_found():
    """The missing dataset id is kept and named, with a hint."""
    error = DatasetNotFoundError("A/B/C")
    assert error.dataset_id == "A/B/C"
    assert str(error).startswith("Unknown DGPJ dataset: A/B/C")
