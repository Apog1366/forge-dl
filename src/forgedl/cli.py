
"""Command-line interface for Forge-DL."""

import asyncio
import os
import time
from pathlib import Path
from typing import Callable
from urllib.parse import unquote, urlsplit

import typer
from rich.console import Console
from rich.progress import (
    BarColumn,
    DownloadColumn,
    Progress,
    TaskProgressColumn,
    TextColumn,
    TimeRemainingColumn,
    TransferSpeedColumn,
)
from rich.table import Table

from .config import ConfigManager
from .database import DownloadDatabase
from .downloader import DownloadManager
from .models import ChunkStatus, Download, DownloadStatus
from .progress import DownloadProgress, ProgressCallbacks


app = typer.Typer(
    name="forgedl",
    help="A simple and reliable command-line download manager.",
    no_args_is_help=True,
)

console = Console()


class RichProgressHandler:
    """Handles Rich progress display for downloads."""

    def __init__(self, console: Console):
        self.progress = Progress(
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            DownloadColumn(),
            TransferSpeedColumn(),
            TimeRemainingColumn(),
            TaskProgressColumn(),
            console=console,
        )
        self.download_tasks: dict[int, int] = {}
        self.chunk_tasks: dict[tuple[int, int], int] = {}

    def start(self) -> None:
        """Start the progress display."""
        self.progress.start()

    def finish(self) -> None:
        """Finish the progress display."""
        self.progress.stop()

    def on_download_progress(self, progress: DownloadProgress) -> None:
        """Handle download progress updates."""
        download_id = progress.download_id

        if download_id not in self.download_tasks:
            # Create task for this download
            task = self.progress.add_task(
                f"ID {download_id}: {progress.filename}",
                total=progress.total_bytes,
            )
            self.download_tasks[download_id] = task

        task_id = self.download_tasks[download_id]
        self.progress.update(
            task_id,
            completed=progress.downloaded_bytes,
            total=progress.total_bytes,
        )

    def on_download_complete(self, download_id: int) -> None:
        """Handle download completion."""
        task_id = self.download_tasks.get(download_id)
        if task_id is None:
            return

        # Find the task by matching its ID against the stored task ID
        task = next(
            (t for t in self.progress.tasks if t.id == task_id),
            None,
        )
        if task is None:
            return

        # Get the last reported downloaded bytes as the final total
        # if total is unknown
        final_total = task.total if task.total is not None else task.completed

        self.progress.update(
            task_id,
            completed=final_total,
            total=final_total,
        )

    def on_download_error(self, download_id: int, error: str) -> None:
        """Handle download error."""
        pass  # Errors are shown in the summary

    def on_chunk_progress(self, download_id: int, chunk_progress) -> None:
        """Handle chunk progress updates."""
        chunk_key = (download_id, chunk_progress.chunk_id)

        # Build description with current progress info
        status_style = {
            ChunkStatus.PENDING.value: "white",
            ChunkStatus.DOWNLOADING.value: "cyan",
            ChunkStatus.COMPLETED.value: "green",
            ChunkStatus.VERIFYING.value: "blue",
            ChunkStatus.VERIFIED.value: "green",
            ChunkStatus.PAUSED.value: "yellow",
            ChunkStatus.CANCELLED.value: "yellow",
            ChunkStatus.FAILED.value: "red",
        }.get(chunk_progress.status, "white")

        status_text = chunk_progress.status
        if chunk_progress.retries > 0:
            status_text += f" (retries: {chunk_progress.retries})"

        description = (
            f"  [dim]DL{download_id}[/] "
            f"[dim]Chunk{chunk_progress.chunk_id}[/] "
            f"[dim]{chunk_progress.start_byte:,}-{chunk_progress.end_byte - 1:,}[/] "
            f"[{status_style}]{status_text}[/]"
        )

        chunk_size = chunk_progress.end_byte - chunk_progress.start_byte

        # Terminal statuses: VERIFIED, CANCELLED - remove the task
        terminal_statuses = {ChunkStatus.COMPLETED.value, ChunkStatus.VERIFYING.value, ChunkStatus.VERIFIED.value, ChunkStatus.CANCELLED.value}

        if chunk_progress.status in terminal_statuses:
            # Remove task if it exists
            if chunk_key in self.chunk_tasks:
                task_id = self.chunk_tasks.pop(chunk_key)
                self.progress.remove_task(task_id)
            return

        # Do not create tasks for PENDING chunks
        if chunk_progress.status == ChunkStatus.PENDING.value:
            return

        if chunk_key not in self.chunk_tasks:
            # Create task for this chunk
            task = self.progress.add_task(
                description,
                total=chunk_size,
                completed=chunk_progress.downloaded_bytes,
            )
            self.chunk_tasks[chunk_key] = task
        else:
            # Update existing task with latest info
            task_id = self.chunk_tasks[chunk_key]
            self.progress.update(
                task_id,
                completed=chunk_progress.downloaded_bytes,
                total=chunk_size,
                description=description,
            )


def get_database_path() -> Path:
    """Return the XDG-compliant database path."""

    data_home = os.environ.get("XDG_DATA_HOME")

    if data_home:
        base = Path(data_home)
        if not base.is_absolute():
            base = Path.home() / ".local" / "share"
    else:
        base = Path.home() / ".local" / "share"

    return base / "forgedl" / "downloads.db"


def get_next_download_id(database: DownloadDatabase) -> int:
    """Generate the next download ID."""

    downloads = database.list_downloads()
    return max((item.id for item in downloads), default=0) + 1


def filename_from_url(url: str) -> str:
    """Extract a filename from a URL."""

    path = urlsplit(url).path
    filename = unquote(Path(path).name)

    if not filename or filename in (".", ".."):
        return "download.bin"

    return filename


def is_http_url(url: str) -> bool:
    """Check whether a URL is a valid HTTP or HTTPS URL."""

    try:
        parsed = urlsplit(url)
        return (
            parsed.scheme in ("http", "https")
            and bool(parsed.netloc)
        )
    except ValueError:
        return False


def read_url_file(input_file: Path) -> list[str]:
    """Read URLs from a text file."""

    input_file = input_file.expanduser()

    try:
        contents = input_file.read_text(encoding="utf-8")
    except OSError as exc:
        raise ValueError(
            f"Cannot read input file '{input_file}': {exc}"
        ) from exc

    urls = []
    invalid_lines = []

    for line_number, line in enumerate(contents.splitlines(), start=1):
        url = line.strip()

        # Ignore empty lines and comments.
        if not url or url.startswith("#"):
            continue

        if not is_http_url(url):
            invalid_lines.append(line_number)
            continue

        urls.append(url)

    if invalid_lines:
        lines = ", ".join(str(number) for number in invalid_lines)
        raise ValueError(
            f"Invalid URL on line(s): {lines}"
        )

    if not urls:
        raise ValueError("The input file contains no URLs.")

    return urls


def open_database() -> DownloadDatabase:
    """Create and connect the application database."""

    database = DownloadDatabase(get_database_path())
    database.connect()
    return database


def create_downloads(
    urls: list[str],
    output: Path | None,
    first_id: int,
) -> list[Download]:
    """Create download objects for a list of URLs."""

    downloads = []
    now = int(time.time())

    for index, url in enumerate(urls):
        if output is not None:
            output_path = output.expanduser()
        else:
            output_path = Path(filename_from_url(url))

        downloads.append(
            Download(
                id=first_id + index,
                url=url,
                output_path=output_path,
                total_bytes=None,
                created_at=now,
                updated_at=now,
            )
        )

    # Reject duplicate destinations before creating database records.
    destinations = [
        item.output_path.resolve()
        for item in downloads
    ]

    if len(destinations) != len(set(destinations)):
        raise ValueError(
            "Multiple URLs have the same destination filename. "
            "Rename the files or use different URLs."
        )

    return downloads


@app.command()
def download(
    url: str | None = typer.Argument(
        None,
        help="HTTP or HTTPS URL to download.",
    ),
    output: Path | None = typer.Option(
        None,
        "--output",
        "-o",
        help="Destination file path for a single download.",
    ),
    input_file: Path | None = typer.Option(
        None,
        "--input-file",
        "-i",
        help="Read multiple URLs from a text file.",
    ),
) -> None:
    """Download one file or multiple files concurrently."""

    # Require exactly one input method.
    if url is not None and input_file is not None:
        console.print(
            "[red]Error:[/] Provide a URL or --input-file, not both."
        )
        raise typer.Exit(code=1)

    if url is None and input_file is None:
        console.print(
            "[red]Error:[/] Provide a URL or use --input-file."
        )
        raise typer.Exit(code=1)

    if input_file is not None and output is not None:
        console.print(
            "[red]Error:[/] --output can only be used with a single URL."
        )
        raise typer.Exit(code=1)

    # Read and validate input before touching the database.
    try:
        if input_file is not None:
            urls = read_url_file(input_file)
        else:
            if not is_http_url(url):
                raise ValueError(
                    "Only valid HTTP and HTTPS URLs are supported."
                )
            urls = [url]

    except ValueError as exc:
        console.print(f"[red]Error:[/] {exc}")
        raise typer.Exit(code=1) from exc

    config = ConfigManager().load_config()
    database = open_database()

    try:
        first_id = get_next_download_id(database)

        try:
            downloads = create_downloads(
                urls,
                output,
                first_id,
            )
        except ValueError as exc:
            console.print(f"[red]Error:[/] {exc}")
            raise typer.Exit(code=1) from exc

        # Create a separate SQLite record for every download.
        added_downloads = []

        try:
            for item in downloads:
                database.add_download(item)
                added_downloads.append(item)

        except Exception as exc:
            console.print(
                f"[red]Database error:[/] {exc}"
            )
            raise typer.Exit(code=1) from exc

        console.print(
            f"Starting [cyan]{len(downloads)}[/] download(s)."
        )
        console.print(
            f"Maximum concurrent downloads: "
            f"[cyan]{config.max_concurrent}[/]"
        )
        console.print()

        for item in downloads:
            console.print(
                f"[cyan]ID {item.id}[/]  "
                f"{item.url}  →  {item.output_path}"
            )

        console.print()

        # Create progress handler
        progress_handler = RichProgressHandler(console)

        # Create progress callbacks
        callbacks = ProgressCallbacks(
            on_download_progress=progress_handler.on_download_progress,
            on_download_complete=progress_handler.on_download_complete,
            on_download_error=progress_handler.on_download_error,
            on_chunk_progress=progress_handler.on_chunk_progress,
        )

        manager = DownloadManager(progress_callback=callbacks, database=database)

        try:
            progress_handler.start()
            try:
                asyncio.run(
                    manager.download_many(downloads, config)
                )
            finally:
                progress_handler.finish()

        except KeyboardInterrupt:
            console.print(
                "\n[yellow]Interrupted by user.[/]"
            )

            for item in downloads:
                if item.status in (
                    DownloadStatus.PENDING,
                    DownloadStatus.DOWNLOADING,
                ):
                    item.status = DownloadStatus.PAUSED
                    item.error = "Interrupted by user"

        except Exception as exc:
            console.print(
                f"[red]Download manager error:[/] {exc}"
            )

            for item in downloads:
                if item.status in (
                    DownloadStatus.PENDING,
                    DownloadStatus.DOWNLOADING,
                ):
                    item.status = DownloadStatus.FAILED
                    item.error = str(exc)

        # Persist the final state of every download.
        for item in added_downloads:
            item.updated_at = int(time.time())
            database.update_download(item)

        # Display a summary.
        completed = 0
        failed = 0
        paused = 0

        console.print("[bold]Download results[/]")

        for item in downloads:
            if item.status == DownloadStatus.COMPLETED:
                completed += 1
                console.print(
                    f"[green]Completed[/]  "
                    f"ID {item.id}: {item.output_path}"
                )

            elif item.status == DownloadStatus.PAUSED:
                paused += 1
                console.print(
                    f"[yellow]Paused[/]     "
                    f"ID {item.id}: {item.output_path}"
                )

            else:
                failed += 1
                console.print(
                    f"[red]Failed[/]     "
                    f"ID {item.id}: {item.error or 'Unknown error'}"
                )

        console.print()
        console.print(
            f"Completed: [green]{completed}[/]  "
            f"Failed: [red]{failed}[/]  "
            f"Paused: [yellow]{paused}[/]"
        )

        if failed or paused:
            raise typer.Exit(code=1)

    finally:
        database.close()


@app.command(name="list")
def list_downloads() -> None:
    """Display download history."""

    database = open_database()

    try:
        downloads = database.list_downloads()

        if not downloads:
            console.print("No downloads found.")
            return

        table = Table(title="Forge-DL Download History")
        table.add_column("ID", justify="right")
        table.add_column("Status")
        table.add_column("Downloaded", justify="right")
        table.add_column("Total", justify="right")
        table.add_column("Destination")

        for item in downloads:
            total = (
                f"{item.total_bytes:,}"
                if item.total_bytes is not None
                else "Unknown"
            )

            table.add_row(
                str(item.id),
                item.status.value,
                f"{item.downloaded_bytes:,}",
                total,
                str(item.output_path),
            )

        console.print(table)

    finally:
        database.close()


@app.command()
def info(
    download_id: int = typer.Argument(
        ...,
        help="Download ID.",
    ),
) -> None:
    """Display details of a specific download."""

    database = open_database()

    try:
        item = database.get_download(download_id)

        if item is None:
            console.print(
                f"[red]Download ID {download_id} not found.[/]"
            )
            raise typer.Exit(code=1)

        console.print(f"[bold]Download ID:[/] {item.id}")
        console.print(f"[bold]URL:[/] {item.url}")
        console.print(f"[bold]Destination:[/] {item.output_path}")
        console.print(f"[bold]Status:[/] {item.status.value}")
        console.print(
            f"[bold]Downloaded:[/] {item.downloaded_bytes:,} bytes"
        )

        if item.total_bytes is not None:
            console.print(
                f"[bold]Total:[/] {item.total_bytes:,} bytes"
            )
        else:
            console.print("[bold]Total:[/] Unknown")

        console.print(f"[bold]Error:[/] {item.error or 'None'}")
        console.print(f"[bold]Created:[/] {item.created_at}")
        console.print(f"[bold]Updated:[/] {item.updated_at}")

    finally:
        database.close()


if __name__ == "__main__":
    app()
