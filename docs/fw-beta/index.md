# `fw-beta`
<!-- markdownlint-disable code-block-style -->

Flywheel CLI (beta) is a Command Line Interface for managing your data and
site configuration within the
[Flywheel Biomedical Research Data Platform](https://flywheel.io/).

## Installing locally

### Linux and OSX

!!! note "Prerequisites"

    The install script requires `bash`, `curl`, `grep`, `tar`, `xz`,
    and `shasum` (or `sha256sum`) in order to download, extract, and
    verify the CLI.

The `stable` version can be installed on Linux and OSX using a bootstrap script:

```bash
curl https://storage.googleapis.com/flywheel-dist/fw-cli/stable/install.sh | bash
```

By default, `fw-beta` will be extracted under `~/.fw` with all of its dependencies.
The installation folder can be customized using the envvar `FW_CLI_INSTALL_DIR`.

Shell profiles are automatically updated to include `fw-beta` on the `PATH` for
bash and zsh using `~/.bash_profile` and `~/.zshenv` respectively.

{{asciinema("install.rec", rows="23")}}

The tab-completion script - requires bash or zsh - can be generated as below:

```bash
fw-beta --completion >/etc/bash_completion.d/fw-beta
```

### Windows

The `stable` version can be installed on Windows using a bootstrap Powershell script:

```powershell
Set-ExecutionPolicy Bypass -Scope Process -Force; iex ((New-Object System.Net.WebClient).DownloadString('https://storage.googleapis.com/flywheel-dist/fw-cli/stable/install.ps1'))
```

### Other versions

While `stable` is recommended since it always points to the most recent CLI tag,
other versions are also available if needed:

- `latest` - the bleeding-egde build from the tip of the `main` branch
- `<branch>` - branch-specific builds for feature testing
- `<tag>` - tag builds for explicitly using a specific version

## Version skew

Establishing a version skew and making the CLI backward- and forward compatible for
a limited number of Flywheel release versions is planned, but we aren't there yet.

While in beta, if you run into any issues please use the CLI version that was released
in tandem with a specific Flywheel release as listed below:

| Flywheel | fw-beta |
|----------|---------|
| `19.2`   | `0.17`  |
| `19.0`   | `0.16`  |
| `18.0`   | `0.14`  |
| `17.6`   | `0.13`  |

## Running in Docker

Alternatively the CLI can be run within the
[`flywheel/cli`](https://hub.docker.com/repository/docker/flywheel/cli) Docker
image:

```bash
docker run --rm -itv$HOME:$HOME -w$HOME \
    -eFW_UID=$(id -u) -eFW_GID=$(id -g) \
    -hfw-beta flywheel/cli \
    fw-beta --help
```

{{usage}}
