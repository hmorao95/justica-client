"""Tests of the ``justica`` command line, driven through ``main(argv)``."""

from __future__ import annotations

import sys

import pytest
import responses

from justica import cli as cli_module
from justica.cli import _filters, main
from tests.conftest import (
    ANNUAL,
    QUARTERLY,
    add_catalogue,
    add_table,
    annual_rows,
    quarterly_rows,
)


def test_filters_parsing():
    """--filters takes a dict or ``column=a|b;other=c`` text."""
    assert _filters(None) is None
    assert _filters("  ") is None
    assert _filters({"Ano": [2024]}) == {"Ano": [2024]}
    assert _filters("Trimestre=Total|1.º trimestre; Tipo=a, b;") == {
        "Trimestre": ["Total", "1.º trimestre"],
        "Tipo": "a, b",
    }
    with pytest.raises(ValueError, match="must look like"):
        _filters("Trimestre")


@pytest.mark.parametrize("command", [["data"], ["to-file", "a.csv"]])
def test_column_given_twice_exits_1(capsys, command):
    """A column given twice is told, with the way to write several values."""
    with pytest.raises(SystemExit) as info:
        main([*command, QUARTERLY, "--filters", "Ano=2023; Trimestre=Total; Ano =2024"])
    assert info.value.code == 1
    assert "gives Ano twice; write its values as Ano=a|b." in capsys.readouterr().err


@responses.activate
def test_several_values():
    """``column=a|b`` keeps the rows of both values."""
    add_table(QUARTERLY, quarterly_rows())
    out = main(
        [
            "data",
            QUARTERLY,
            "--filters",
            "Ano=2023|2024;Trimestre=Total;TipoPessoa=Total",
        ]
    )
    assert out.splitlines()[1:] == ["2024,Total,Total,31", "2023,Total,Total,30"]


def test_shortcuts():
    """``shortcuts`` lists the short names as CSV."""
    out = main(["shortcuts"])
    assert out.startswith("name,dataset_id,description\n")
    assert f"insolvencies,{QUARTERLY}," in out


@responses.activate
def test_datasets():
    """``datasets`` prints the catalogue without long texts."""
    add_catalogue()
    out = main(["datasets", "insolvências"])
    lines = out.splitlines()
    assert (
        lines[0] == "dataset_id,title,frequency,first,last,modified,dimensions,metrics"
    )
    assert len(lines) == 2
    assert lines[1].startswith(QUARTERLY)


@responses.activate
def test_info_in_english():
    """``info`` describes a dataset, in the language asked for."""
    add_catalogue("en")
    out = main(["--language", "en", "info", "insolvencies"])
    assert out["dataset_id"] == QUARTERLY
    assert out["title"] == "Made-up insolvencies"
    assert out["first"] == "2023-01-01"
    assert out["modified"] == "2026-09-17T00:00:00"


@responses.activate
def test_data():
    """``data`` prints the filtered table as CSV."""
    add_table(QUARTERLY, quarterly_rows())
    out = main(
        [
            "data",
            "insolvencies",
            "--filters",
            "Trimestre=Total;TipoPessoa=Total",
            "--start",
            "2024",
        ]
    )
    assert out == "Ano,Trimestre,TipoPessoa,NumeroProcessos\n2024,Total,Total,31"


@responses.activate
def test_data_dict_filter():
    """A dict filter works too."""
    add_table(QUARTERLY, quarterly_rows())
    out = main(
        ["data", QUARTERLY, "--filters", "{Trimestre: Total, TipoPessoa: Total}"]
    )
    assert out.count("\n") == 2


@pytest.mark.parametrize(
    "command",
    [["datasets"], ["shortcuts"], ["data", ANNUAL], ["data", ANNUAL, "--end", "2000"]],
)
@responses.activate
def test_no_empty_line_after_the_csv(capsys, command):
    """The printed CSV ends with its last row, or its header."""
    add_catalogue()
    add_table(ANNUAL, annual_rows())
    main(command)
    printed = capsys.readouterr().out
    assert printed.endswith("\n")
    assert "" not in printed.splitlines()


@responses.activate
def test_to_file(tmp_path):
    """``to-file`` writes the file and reports the rows."""
    add_table(ANNUAL, annual_rows())
    path = tmp_path / "acts.csv"
    out = main(["to-file", str(path), ANNUAL, "--end", "2023"])
    assert out == f"Wrote 2 rows to {path}"
    assert path.read_text("utf-8").startswith("Ano,TipoActoN1,NumeroActos,Taxa")


@responses.activate
def test_to_file_without_rows_exits_1(tmp_path, capsys):
    """A misspelt label is named, and the earlier file stays as it was."""
    add_table(ANNUAL, annual_rows())
    path = tmp_path / "acts.csv"
    main(["to-file", str(path), ANNUAL])
    before = path.read_bytes()
    with pytest.raises(SystemExit) as info:
        main(["to-file", str(path), ANNUAL, "--filters", "TipoActoN1=Descricoes"])
    assert info.value.code == 1
    told = capsys.readouterr().err
    assert f"{ANNUAL} has no row with TipoActoN1=Descricoes." in told
    assert f"The selection has no rows, so {path} was left as it was" in told
    assert path.read_bytes() == before


@responses.activate
def test_unknown_dataset_exits_1(capsys):
    """An expected error prints a message and exits 1."""
    add_table(ANNUAL, "Not found", status=404, content_type="text/plain")
    with pytest.raises(SystemExit) as info:
        main(["data", ANNUAL])
    assert info.value.code == 1
    assert "Unknown DGPJ dataset" in capsys.readouterr().err


def test_bad_language_exits_1(capsys):
    """An unknown language is refused."""
    with pytest.raises(SystemExit) as info:
        main(["--language", "fr", "shortcuts"])
    assert info.value.code == 1
    assert "'pt' or 'en'" in capsys.readouterr().err


@responses.activate
def test_cache_flags(tmp_path):
    """--cache-dir caches answers; --no-cache turns it off again."""
    add_table(ANNUAL, annual_rows())
    main(["--cache-dir", str(tmp_path), "data", ANNUAL])
    main(["--cache-dir", str(tmp_path), "data", ANNUAL])
    assert len(responses.calls) == 1
    main(["--cache-dir", str(tmp_path), "--no-cache", "data", ANNUAL])
    assert len(responses.calls) == 2


def test_cli_entry_point(monkeypatch, capsys):
    """The console script prints the output once and returns None."""
    monkeypatch.setattr(sys, "argv", ["justica", "shortcuts"])
    assert cli_module.cli() is None
    assert capsys.readouterr().out.startswith("name,dataset_id")
