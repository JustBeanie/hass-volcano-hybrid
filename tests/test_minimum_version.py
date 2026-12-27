"""The minimum Home Assistant version is declared in step everywhere."""

from __future__ import annotations

import json
from pathlib import Path
import re
import shutil

from homeassistant.util.yaml import load_yaml
import pytest

ROOT = Path(__file__).parent.parent
PIN = re.compile(r"^pytest-homeassistant(?:\[[^\]]*\])?\s*==\s*([^\s#;]+)", re.M)


def _normalize(version: str) -> str:
    """Write 2026.11 as 2026.11.0, so the two compare equal."""
    return f"{version}.0" if version.count(".") == 1 else version


def _declarations(root: Path) -> dict[str, str | None]:
    """Return each file's declared minimum, None where it has none."""
    found: dict[str, str | None] = {}

    hacs = json.loads((root / "hacs.json").read_text(encoding="utf-8"))
    found["hacs.json"] = hacs.get("homeassistant")

    requirements = (root / "requirements_test.txt").read_text(encoding="utf-8")
    pin = PIN.search(requirements)
    found["requirements_test.txt"] = pin[1] if pin else None

    for path in sorted((root / "blueprints").rglob("*.yaml")):
        blueprint = load_yaml(path)["blueprint"]
        version = blueprint.get("homeassistant", {}).get("min_version")
        found[path.relative_to(root).as_posix()] = version
    return found


def _problems(root: Path) -> list[str]:
    """Describe every missing declaration and every one unlike hacs.json."""
    found = _declarations(root)
    expected = found["hacs.json"]
    problems = []
    if not any(path.startswith("blueprints/") for path in found):
        problems.append("blueprints/: no blueprints found")
    for path, version in found.items():
        # An unquoted 2026.10 in YAML is the number 2026.1, so only text counts.
        if not isinstance(version, str):
            problems.append(f"{path}: missing minimum version (found {version!r})")
        elif isinstance(expected, str) and _normalize(version) != _normalize(expected):
            problems.append(f"{path}: {version}, but hacs.json says {expected}")
    return problems


def test_the_declarations_agree() -> None:
    assert _problems(ROOT) == []


@pytest.fixture
def copy(tmp_path: Path) -> Path:
    """Copy the files that declare the minimum, to be broken."""
    for name in ("hacs.json", "requirements_test.txt"):
        shutil.copy(ROOT / name, tmp_path / name)
    shutil.copytree(ROOT / "blueprints", tmp_path / "blueprints")
    return tmp_path


DECLARING = sorted(_declarations(ROOT))


def _rewrite(root: Path, name: str, pattern: str, replacement: str) -> None:
    path = root / name
    text, count = re.subn(pattern, replacement, path.read_text(encoding="utf-8"))
    assert count == 1
    path.write_text(text, encoding="utf-8")


def _declared(name: str) -> str:
    version = _declarations(ROOT)[name]
    assert version
    return re.escape(version)


@pytest.mark.parametrize("name", DECLARING)
def test_drift_in_any_one_declaration_is_reported(copy: Path, name: str) -> None:
    _rewrite(copy, name, _declared(name), "2020.1.0")
    problems = _problems(copy)
    # A wrong hacs.json makes every other file disagree with it.
    if name == "hacs.json":
        assert len(problems) == len(DECLARING) - 1
    else:
        assert len(problems) == 1
        assert problems[0].startswith(f"{name}: 2020.1.0, but hacs.json says")


@pytest.mark.parametrize("name", DECLARING)
def test_a_missing_declaration_is_reported(copy: Path, name: str) -> None:
    key = {
        "hacs.json": '"homeassistant"',
        "requirements_test.txt": r"pytest-homeassistant\[bluetooth\]==",
    }.get(name, "min_version:")
    renamed = '"other"' if name == "hacs.json" else "other:"
    _rewrite(copy, name, key, renamed)
    assert _problems(copy) == [f"{name}: missing minimum version (found None)"]


def test_a_short_version_is_the_same_version(copy: Path) -> None:
    hacs = json.loads((copy / "hacs.json").read_text(encoding="utf-8"))
    hacs["homeassistant"] = hacs["homeassistant"].removesuffix(".0")
    (copy / "hacs.json").write_text(json.dumps(hacs), encoding="utf-8")
    assert _problems(copy) == []


def test_no_blueprints_is_reported(copy: Path) -> None:
    shutil.rmtree(copy / "blueprints")
    assert _problems(copy) == ["blueprints/: no blueprints found"]
