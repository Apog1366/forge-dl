
"""Allow Forge-DL to run as a Python module."""

from forgedl.cli import app

def main() -> None:
    """Entry point for the forgedl command."""
    app()

if __name__ == "__main__":
    main()
