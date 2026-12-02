
# Forge-DL

A simple, reliable HTTP/HTTPS command-line download manager for Linux.

## Features

- HTTP and HTTPS downloads
- Resume support with HTTP range requests
- Automatic retries with exponential backoff
- Optional bandwidth limiting
- SQLite download history
- TOML configuration
- Rich terminal interface

## Installation

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
```

## Usage

Download a file:

```bash
forgedl download https://example.com/file.zip
```

Specify an output path:

```bash
forgedl download https://example.com/file.zip -o ~/Downloads/file.zip
```

List downloads:

```bash
forgedl list
```

Show download information:

```bash
forgedl info 1
```

## Configuration

Configuration:
`~/.config/forgedl/config.toml`

Database:
`~/.local/share/forgedl/downloads.db`

## Development

Run tests:

```bash
pytest
```

Check code quality:

```bash
ruff check .
```

## License

MIT
