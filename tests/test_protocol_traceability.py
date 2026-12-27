"""Every protocol constant has a row in docs/PROTOCOL.md, and the other way round.

A wrong mask is easy to write and hard to notice: one made the Volcano show a
steady 40 degrees. The page says where each came from.
"""

from __future__ import annotations

import ast
from pathlib import Path
import re

import pytest

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "custom_components" / "storzandbickel_ble"
PAGE = (ROOT / "docs" / "PROTOCOL.md").read_text(encoding="utf-8")

# The heading of each module's section, and a constant that must be found in it.
MODULES = {
    "volcano": ("Volcano Hybrid", ("MASK_TARGET_REACHED", 0x0400)),
    "crafty": ("Crafty and Crafty+", ("CHAR_MINUTES", 0x1E3)),
    "qvap": ("Venty and Veazy", ("CMD_FIND", 0x0D)),
}
UUID = re.compile(r"([0-9a-f]{8})(-[0-9a-f]{4}){3}-[0-9a-f]{12}")
ROW = re.compile(r"^\| `(\w+)` \| `(?:0x)?([0-9a-fA-F]+)` \|(.*)\|$", re.MULTILINE)
CONFIDENCE = {"Seen", "Documented", "App", "Community"}


def _values(node: ast.expr, source: str) -> list[int]:
    """Return the UUIDs and hexadecimal numbers a constant is made of."""
    match node:
        case ast.Constant(value=str(text)) if found := UUID.fullmatch(text):
            return [int(found[1], 16)]
        case ast.Constant(value=int(number)):
            segment = ast.get_source_segment(source, node) or ""
            return [number] if segment.startswith("0x") else []
        case ast.Call(func=ast.Name(id="_uuid"), args=[argument]):
            return _values(argument, source)
        case ast.Dict(keys=keys):
            return [value for key in keys if key for value in _values(key, source)]
    return []


def _in_code(module: str) -> set[tuple[str, int]]:
    """Return every protocol constant at the top level of a module."""
    source = (PACKAGE / f"{module}.py").read_text(encoding="utf-8")
    found = set()
    for statement in ast.parse(source).body:
        match statement:
            case ast.Assign(targets=[ast.Name(id=name)], value=value):
                pass
            case ast.AnnAssign(target=ast.Name(id=name), value=ast.expr() as value):
                pass
            case _:
                continue
        found |= {(name, number) for number in _values(value, source)}
    return found


def _rows(module: str) -> list[tuple[str, int, list[str]]]:
    """Return the name, value and other cells of a section's rows."""
    section = PAGE.split(f"\n## {MODULES[module][0]}\n")[1].split("\n## ")[0]
    return [
        (name, int(value, 16), [cell.strip() for cell in rest.split("|")])
        for name, value, rest in ROW.findall(section)
    ]


@pytest.mark.parametrize("module", MODULES)
def test_the_page_and_the_code_agree(module: str) -> None:
    """The same constants with the same values, on both sides."""
    in_code = _in_code(module)
    # Guard: finding nothing must not pass.
    assert MODULES[module][1] in in_code

    assert {(name, value) for name, value, _ in _rows(module)} == in_code


@pytest.mark.parametrize("module", MODULES)
def test_every_row_says_where_it_comes_from(module: str) -> None:
    """A meaning, a source and how sure it is."""
    for name, _, (meaning, source, confidence) in _rows(module):
        assert meaning and source, name
        assert confidence in CONFIDENCE, name
