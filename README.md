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

## Troubleshooting

CLI create separate log file for every run. Available configuration options:

- `FW_CLI_LOG_DIR` log files home dir (default: `~/.fw/logs`)
- `FW_CLI_LOG_BACKUP_COUNT` number of backups (default: 20)

If something wrong with the output it is suggested to capture the output of the
CLI using the unix [https://man7.org/linux/man-pages/man1/script.1.html](script(1))
command and send it to us to help diagnosing any wierd output formatting
or progress reporting that we can later replay to see exactly what you saw.

```bash
script -q -e -T cli.out.timing cli.out -c "fw --help"
```

To replay the output use the Unix
[https://man7.org/linux/man-pages/man1/scriptreplay.1.html](scriptreplay(1)) command:

```bash
scriptreplay -T cli.out.timing cli.out
```

## License

[![MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
