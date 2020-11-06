# CLI

Flywheel command line interface.

- [Documentation](DOCS.md)

## Installation

```bash
curl https://gitlab.com/flywheel-io/tools/app/cli/-/raw/master/install.sh | \
sh -s [VERSION]
```

Everything including the dependencies will be installed at `$HOME/.fw` by default.
Use the `FW_CLI_INSTALL_DIR` environment variable to override the install directory.

The `fw` command will be located at `$HOME/.fw/bin`.

This path will be added to your `PATH` environment variable by
modifying existing profile files:

- `$HOME/.profile`
- `$HOME/.bash_profile`
- `${ZDOTDIR:-$HOME}/.zshrc`

Supported Operating Systems:

- OSX 10.10+
- Fedora 21+
- RHEL/CentOS 7+
- openSUSE 13.2+
- Debian 8+ (Jessie)
- Ubuntu 14.04+

For linux systems glibc 2.19+ is required.

## Usage

```python
fw login
fw status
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
