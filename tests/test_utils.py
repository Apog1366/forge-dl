
"""Tests for Forge-DL utility functions."""

import pytest

from forgedl.utils import calculate_progress, format_bytes


@pytest.mark.parametrize(
    ("size", "expected"),
    [
        (0, "0.0 B"),
        (512, "512.0 B"),
        (1024, "1.0 KB"),
        (1024 * 1024, "1.0 MB"),
        (1024**3, "1.0 GB"),
        (None, "Unknown"),
    ],
)
def test_format_bytes(size: int | None, expected: str) -> None:
    assert format_bytes(size) == expected


def test_format_bytes_rejects_negative_size() -> None:
    with pytest.raises(ValueError):
        format_bytes(-1)


def test_calculate_progress() -> None:
    assert calculate_progress(100, 50) == 50.0
    assert calculate_progress(100, 100) == 100.0
    assert calculate_progress(100, 0) == 0.0


def test_calculate_progress_unknown_total() -> None:
    assert calculate_progress(None, 500) == 0.0


def test_calculate_progress_zero_total() -> None:
    assert calculate_progress(0, 0) == 0.0


@pytest.mark.parametrize(
    ("total", "downloaded"),
    [
        (100, -1),
        (-1, 0),
        (100, 101),
    ],
)
def test_calculate_progress_rejects_invalid_values(
    total: int,
    downloaded: int,
) -> None:
    with pytest.raises(ValueError):
        calculate_progress(total, downloaded)
