
"""Command-level tests for Forge-DL CLI progress lifecycle."""

from io import StringIO
from pathlib import Path
from types import SimpleNamespace

import pytest
from rich.console import Console
from typer.testing import CliRunner

import forgedl.cli as cli
from forgedl.models import Download, DownloadStatus


@pytest.mark.parametrize(
    ("scenario", "expected_status", "expected_error", "expected_exit_code"),
    [
        ("success", DownloadStatus.COMPLETED, None, 0),
        (
            "error",
            DownloadStatus.FAILED,
            "Simulated download-manager failure",
            1,
        ),
        (
            "interrupt",
            DownloadStatus.PAUSED,
            "Interrupted by user",
            1,
        ),
    ],
)
def test_download_command_always_finishes_progress(
    scenario: str,
    expected_status: DownloadStatus,
    expected_error: str | None,
    expected_exit_code: int,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify progress lifecycle and status handling for all outcomes."""

    events: list[str] = []

    download = Download(
        id=1,
        url="https://example.com/file.bin",
        output_path=tmp_path / "file.bin",
        total_bytes=None,
    )

    class FakeDatabase:
        def __init__(self) -> None:
            self.added: list[Download] = []
            self.updated: list[Download] = []

        def add_download(self, item: Download) -> None:
            self.added.append(item)

        def update_download(self, item: Download) -> None:
            self.updated.append(item)

        def close(self) -> None:
            pass

    database = FakeDatabase()

    class ProgressHandlerSpy:
        def __init__(self, console: Console) -> None:
            self.console = console

        def start(self) -> None:
            events.append("start")

        def finish(self) -> None:
            events.append("finish")

        def on_download_progress(self, progress) -> None:
            pass

        def on_download_complete(self, download_id: int) -> None:
            pass

        def on_download_error(
            self,
            download_id: int,
            error: str,
        ) -> None:
            pass

        def on_chunk_progress(
            self,
            download_id: int,
            chunk_progress,
        ) -> None:
            pass

    class FakeDownloadManager:
        def __init__(self, progress_callback, database=None) -> None:
            self.progress_callback = progress_callback
            self.database = database

        async def download_many(
            self,
            downloads: list[Download],
            config,
        ) -> None:
            events.append("download_many")

            # Progress must already be running before downloads begin.
            assert events == ["start", "download_many"]

            downloads[0].status = DownloadStatus.DOWNLOADING

            if scenario == "error":
                raise RuntimeError(
                    "Simulated download-manager failure"
                )

            if scenario == "interrupt":
                raise KeyboardInterrupt

            downloads[0].status = DownloadStatus.COMPLETED

    config = SimpleNamespace(max_concurrent=2)

    monkeypatch.setattr(
        cli,
        "console",
        Console(file=StringIO(), force_terminal=False),
    )
    monkeypatch.setattr(
        cli,
        "ConfigManager",
        lambda: SimpleNamespace(load_config=lambda: config),
    )
    monkeypatch.setattr(
        cli,
        "open_database",
        lambda: database,
    )
    monkeypatch.setattr(
        cli,
        "get_next_download_id",
        lambda db: 1,
    )
    monkeypatch.setattr(
        cli,
        "create_downloads",
        lambda urls, output, first_id: [download],
    )
    monkeypatch.setattr(
        cli,
        "RichProgressHandler",
        ProgressHandlerSpy,
    )
    monkeypatch.setattr(
        cli,
        "DownloadManager",
        FakeDownloadManager,
    )

    runner = CliRunner()

    result = runner.invoke(
        cli.app,
        ["download", "https://example.com/file.bin"],
    )

    assert result.exit_code == expected_exit_code, result.output

    if expected_exit_code == 0:
        assert result.exception is None
    else:
        assert isinstance(result.exception, SystemExit)
        assert result.exception.code == expected_exit_code

    # Progress starts before download_many and always stops afterward.
    assert events == ["start", "download_many", "finish"]

    # Verify command-level status handling.
    assert download.status == expected_status

    if expected_error is None:
        assert download.error is None
    else:
        assert download.error == expected_error

    # Verify that the database record is persisted.
    assert database.added == [download]
    assert database.updated == [download]
