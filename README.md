# Flywheel CLI (beta)

Flywheel command line interface for managing data and site configuration.

## Installation

```bash
curl https://storage.googleapis.com/flywheel-dist/fw-cli/stable/install.sh | bash
```

## Usage

Most commands require authentication - log in to your site first:

```bash
fw-beta login
```

Use `--help` to explore the available commands and options:

```bash
fw-beta --help
```

## Development

Once cloned, install the project using `poetry` and enable `pre-commit`:

```bash
poetry install -E all
pre-commit install
```

The `fw-beta` command is available if you enter a `poetry shell`.

## License

[![MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
