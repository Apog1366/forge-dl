
"""Utility functions for Forge-DL."""



def format_bytes(size: int | None) -> str:
    """Format bytes to a human-readable string."""
    if size is None:
        return "Unknown"

    if size < 0:
        raise ValueError("Size cannot be negative")

    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024:
            return f"{size:.1f} {unit}"
        size /= 1024

    return f"{size:.1f} PB"


def calculate_progress(total: int | None, downloaded: int) -> float:
    """Calculate download progress percentage."""
    if downloaded < 0:
        raise ValueError("Downloaded bytes cannot be negative")

    if total is None:
        return 0.0

    if total < 0:
        raise ValueError("Total bytes cannot be negative")

    if total == 0:
        return 0.0

    if downloaded > total:
        raise ValueError("Downloaded bytes cannot exceed total bytes")

    return (downloaded / total) * 100.0
