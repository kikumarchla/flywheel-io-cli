# package

Package description.

## Installation

Add as a [`poetry`](https://python-poetry.org/docs/) dependency to your project:

```bash
poetry add git+https://gitlab.com/flywheel-io/tools/<subgroup>/package
```

## Usage

```python
from package.module import square
assert square(2) == 4
```

## Development

Install the package and it's dependencies using `poetry` and enable
[`pre-commit`](https://pre-commit.com/):

```bash
poetry install
pre-commit install
```

## License

[![MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
