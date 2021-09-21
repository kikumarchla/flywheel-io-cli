# Flywheel CLI (beta)

Flywheel command line interface for managing data and site configuration.

## Installation

```bash
curl https://storage.googleapis.com/flywheel-dist/fw-cli/latest/install.sh | bash
```

## Usage

Most commands require authentication - log in to your site first:

```bash
fw login
```

Use `--help` to explore the available commands and options:

```bash
fw --help
```

## Development

Once cloned, install the project using `poetry` and enable `pre-commit`:

```bash
poetry install
pre-commit install
```

The `fw` command is available if you enter a `poetry shell`.

## License

[![MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
