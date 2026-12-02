"""Database operations for Forge-DL."""

import sqlite3
from pathlib import Path

from .models import Download, DownloadStatus


class DownloadDatabase:
    """Manage persistent download records using SQLite."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.connection: sqlite3.Connection | None = None

    def connect(self) -> None:
        """Connect to the database and create tables."""
        if self.connection is not None:
            return

        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        self.connection = sqlite3.connect(
            self.db_path,
            timeout=30.0,
        )
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA journal_mode=WAL")
        self._create_tables()

    def close(self) -> None:
        """Close the database connection."""
        if self.connection is not None:
            self.connection.close()
            self.connection = None

    def _get_connection(self) -> sqlite3.Connection:
        """Return the active database connection."""
        if self.connection is None:
            raise RuntimeError("Database is not connected")
        return self.connection

    def _create_tables(self) -> None:
        """Create the downloads table if necessary."""
        connection = self._get_connection()

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS downloads (
                id INTEGER PRIMARY KEY,
                url TEXT NOT NULL,
                output_path TEXT NOT NULL,
                total_bytes INTEGER,
                downloaded_bytes INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL,
                error TEXT,
                etag TEXT,
                last_modified TEXT,
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL
            )
            """
        )
        connection.commit()

    @staticmethod
    def _row_to_download(row: sqlite3.Row) -> Download:
        """Convert a database row into a Download object."""
        return Download(
            id=row["id"],
            url=row["url"],
            output_path=Path(row["output_path"]),
            total_bytes=row["total_bytes"],
            downloaded_bytes=row["downloaded_bytes"],
            status=DownloadStatus(row["status"]),
            error=row["error"],
            etag=row["etag"],
            last_modified=row["last_modified"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def add_download(self, download: Download) -> int:
        """Insert a new download record."""
        connection = self._get_connection()

        connection.execute(
            """
            INSERT INTO downloads (
                id, url, output_path, total_bytes, downloaded_bytes,
                status, error, etag, last_modified, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                download.id,
                download.url,
                str(download.output_path),
                download.total_bytes,
                download.downloaded_bytes,
                download.status.value,
                download.error,
                download.etag,
                download.last_modified,
                download.created_at,
                download.updated_at,
            ),
        )
        connection.commit()
        return download.id

    def get_download(self, download_id: int) -> Download | None:
        """Retrieve a download by its ID."""
        connection = self._get_connection()

        row = connection.execute(
            "SELECT * FROM downloads WHERE id = ?",
            (download_id,),
        ).fetchone()

        if row is None:
            return None

        return self._row_to_download(row)

    def list_downloads(self) -> list[Download]:
        """List downloads, newest updates first."""
        connection = self._get_connection()

        rows = connection.execute(
            """
            SELECT * FROM downloads
            ORDER BY updated_at DESC, id DESC
            """
        ).fetchall()

        return [self._row_to_download(row) for row in rows]

    def update_download(self, download: Download) -> None:
        """Update an existing download record."""
        connection = self._get_connection()

        cursor = connection.execute(
            """
            UPDATE downloads
            SET
                url = ?,
                output_path = ?,
                total_bytes = ?,
                downloaded_bytes = ?,
                status = ?,
                error = ?,
                etag = ?,
                last_modified = ?,
                created_at = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                download.url,
                str(download.output_path),
                download.total_bytes,
                download.downloaded_bytes,
                download.status.value,
                download.error,
                download.etag,
                download.last_modified,
                download.created_at,
                download.updated_at,
                download.id,
            ),
        )

        if cursor.rowcount == 0:
            raise ValueError(f"Download ID {download.id} does not exist")

        connection.commit()
