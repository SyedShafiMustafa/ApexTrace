from __future__ import annotations

from pathlib import Path

import pytest
from support import FakeTelemetrySource, make_snapshot

from apextrace.core.config import Settings
from apextrace.ingestion import cli


def _install(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, source: FakeTelemetrySource
) -> Settings:
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{(tmp_path / 'cli.sqlite3').as_posix()}",
        telemetry_data_dir=tmp_path / "telemetry",
        fastf1_cache_dir=tmp_path / "cache",
    )
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    monkeypatch.setattr(cli, "FastF1Client", lambda _cache_dir: source)
    return settings


def _args() -> list[str]:
    return ["--year", "2024", "--event", "Italian Grand Prix", "--session", "Q"]


def test_successful_cli_run_reports_completion(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = FakeTelemetrySource(snapshot=make_snapshot(laps_per_driver=2))
    settings = _install(monkeypatch, tmp_path, source)

    exit_code = cli.main(_args())

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "Ingestion summary" in captured.out
    assert "status:        completed" in captured.out
    assert "files written: 4" in captured.out
    assert source.load_calls == [(2024, "Italian Grand Prix", "Q")]
    assert Path(settings.database_url.removeprefix("sqlite:///")).is_file()


def test_partial_run_returns_exit_code_three(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = FakeTelemetrySource(
        snapshot=make_snapshot(laps_per_driver=2), unavailable={("16", 1)}
    )
    _install(monkeypatch, tmp_path, source)

    exit_code = cli.main(_args())

    captured = capsys.readouterr()
    assert exit_code == 3
    assert "partial" in captured.out
    assert "unavailable:   1" in captured.out


def test_load_failure_returns_exit_code_one(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = FakeTelemetrySource(
        snapshot=make_snapshot(), load_error=RuntimeError("upstream unavailable")
    )
    _install(monkeypatch, tmp_path, source)

    exit_code = cli.main(_args())

    captured = capsys.readouterr()
    assert exit_code == 1
    assert "Ingestion failed" in captured.err
    assert "Traceback" not in captured.err


def test_dry_run_writes_no_telemetry(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = FakeTelemetrySource(snapshot=make_snapshot(laps_per_driver=2))
    _install(monkeypatch, tmp_path, source)

    exit_code = cli.main([*_args(), "--dry-run"])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "dry run" in captured.out
    assert "No data was written" in captured.out
    assert not list((tmp_path / "telemetry").rglob("*.parquet"))


def test_missing_required_arguments_exit_with_usage_error() -> None:
    with pytest.raises(SystemExit) as excinfo:
        cli.main(["--year", "2024"])

    assert excinfo.value.code == 2
