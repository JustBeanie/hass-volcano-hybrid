"""Tests for the prerelease job's deprecation log check."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "check_deprecation_log.py"


@pytest.fixture(scope="module")
def script() -> ModuleType:
    """Load the script the way the workflow runs it."""
    spec = importlib.util.spec_from_file_location("check_deprecation_log", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "line",
    [
        "WARNING  homeassistant.helpers.frame:frame.py:1 Detected that custom "
        "integration 'storzandbickel_ble' calls a thing. This will stop working "
        "in Home Assistant 2027.6",
        "WARNING  custom_components.storzandbickel_ble.sensor:sensor.py:9 The "
        "deprecated constant X was used",
        "custom_components/storzandbickel_ble/light.py:4: DeprecationWarning: old",
        "Detected code at custom_components/storzandbickel_ble/deprecation.py, "
        "line 3 that is deprecated",
        "WARNING  custom_components.storzandbickel_ble.deprecation:deprecation.py:9 "
        "async_old will stop working",
    ],
)
def test_a_report_about_the_integration_counts(script: ModuleType, line: str) -> None:
    assert script.matches(line) == [line]


@pytest.mark.parametrize(
    "line",
    [
        # Other code.
        "Detected that custom integration 'other' uses a deprecated thing",
        "WARNING  homeassistant.components.x:x.py:1 This will stop working",
        # Ours, but nothing deprecated by Home Assistant.
        "WARNING  custom_components.storzandbickel_ble.coordinator:coordinator.py:1"
        " Lost connection",
        # The integration's own names.
        "WARNING  custom_components.storzandbickel_ble.deprecation:deprecation.py:9"
        " Could not read an automation",
        "WARNING  custom_components.storzandbickel_ble.migration:migration.py:143 "
        "Importing 1 entries from before 4.0. This upgrade path is deprecated and "
        "is removed in the next major release",
        "tests/test_deprecation.py::test_x[custom_components.storzandbickel_ble] ",
        "tests/test_deprecation.py::test_a_deprecated_sensor PASSED",
        "custom_components.storzandbickel_ble issue deprecated_sensor_used_abc",
        "custom_components/storzandbickel_ble/deprecation.py 100%",
        "tests/test_x.py::test_y['storzandbickel_ble' is deprecated] PASSED",
        "FAILED tests/test_x.py::test_y['storzandbickel_ble' will stop working]",
    ],
)
def test_other_lines_are_ignored(script: ModuleType, line: str) -> None:
    assert script.matches(line) == []


def test_reports_fail_and_reach_the_summary(
    script: ModuleType,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    line = "'storzandbickel_ble' is deprecated"
    log = tmp_path / "pytest.log"
    log.write_text(f"ok\n{line}\n{line}\n", encoding="utf-8")
    summary = tmp_path / "summary"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))

    assert script.main(str(log)) == 1

    assert summary.read_text(encoding="utf-8").count(line) == 1
    assert line in capsys.readouterr().out


def test_a_clean_log_passes(
    script: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log = tmp_path / "pytest.log"
    log.write_text("all passed\n", encoding="utf-8")
    summary = tmp_path / "summary"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))

    assert script.main(str(log)) == 0
    assert not summary.exists()
