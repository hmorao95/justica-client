"""Tests of the short names and ``resolve``."""

from __future__ import annotations

import re

import pytest

from justica.datasets import SHORTCUTS, resolve


def test_shortcut_resolves_to_its_dataset():
    """A short name stands for its dataset id, case ignored."""
    assert (
        resolve("insolvencies")
        == "Tribunais/Judiciais1Instancia/InsolvenciasDecretadas"
    )
    assert resolve("  Crimes ") == (
        "Policias/CriminalidadeRegistada/CrimesRegistadosAutoridadesPoliciais"
    )


def test_dataset_id_is_trimmed():
    """A dataset id is used as given, without spaces or outer slashes."""
    assert resolve(" /A1/B/C/ ") == "A1/B/C"


def test_bad_names_are_refused():
    """An empty name, or text shaped like no id, is a ValueError."""
    for name in ("", "   "):
        with pytest.raises(ValueError, match="Give a dataset id"):
            resolve(name)
    for name in ("nope", "A/B", "A/B/C/D", "A/B/C D"):
        with pytest.raises(ValueError, match="neither a short name"):
            resolve(name)


def test_shortcuts_are_well_formed():
    """Short names are lower-case words; ids are unique and well formed."""
    ids = [s.dataset_id for s in SHORTCUTS.values()]
    assert len(set(ids)) == len(ids)
    for name, shortcut in SHORTCUTS.items():
        assert re.fullmatch(r"[a-z]+(?:-[a-z]+)*", name)
        assert shortcut.description
        assert resolve(shortcut.dataset_id) == shortcut.dataset_id
