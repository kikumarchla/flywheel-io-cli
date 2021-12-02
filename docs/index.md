# `fw-beta`

Flywheel CLI (beta) is a Command Line Interface for managing your data and
site configuration within the
[Flywheel Biomedical Research Data Platform](https://www.flywheel.io/).

## Installing locally

The `stable` version can be installed on OSX and Linux using a bootstrap script:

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

While `stable` is recommended since it always points to the most recent CLI tag,
other versions are also available if needed:

- `latest` - the bleeding-egde build from the tip of the `main` branch
- `<branch>` - branch-specific builds for feature testing
- `<tag>` - tag builds for explicitly using a specific version

## Running in Docker

Alternatively the CLI can be run within the
[`flywheel/cli`](https://hub.docker.com/repository/docker/flywheel/cli) Docker
image:

```bash
docker run --rm -itv $HOME:$HOME -w $HOME \
    -e FW_UID=$(id -u) -e FW_GID=$(id -g) \
    -h cli flywheel/cli fw-beta --help
```

{{usage}}
