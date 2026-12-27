"""Execute the Python examples in the README and docs, so documentation cannot drift."""

from __future__ import annotations

import doctest
import re
from pathlib import Path

import pytest

from greektext._cli import main

ROOT = Path(__file__).resolve().parent.parent
DOCUMENTS = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]


@pytest.mark.parametrize("path", DOCUMENTS, ids=lambda p: p.name)
def test_examples(path: Path) -> None:
    result = doctest.testfile(
        str(path),
        module_relative=False,
        optionflags=doctest.NORMALIZE_WHITESPACE,
        encoding="utf-8",
    )
    assert result.failed == 0


def test_readme_has_examples() -> None:
    parser = doctest.DocTestParser()
    examples = parser.get_examples((ROOT / "README.md").read_text(encoding="utf-8"))
    assert len(examples) > 20


def test_readme_lists_the_cli_subcommands(capsys: pytest.CaptureFixture[str]) -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    listed = re.search(r"^Subcommands: (.+?)\.", readme, re.MULTILINE | re.DOTALL)
    assert listed is not None
    main([])  # no subcommand: prints the help
    commands = re.findall(r"^    ([a-z]+)\b", capsys.readouterr().err, re.MULTILINE)
    assert commands
    assert re.findall(r"`(\w+)`", listed.group(1)) == commands
