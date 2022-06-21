FROM flywheel/python:main.4646a8dc
WORKDIR /src
RUN apt-get update; \
    apt-get install -y --no-install-recommends bash-completion=1:2.11-2; \
    echo ". /etc/bash_completion" >>~/.bashrc; \
    rm -rf /var/lib/apt/lists/*
COPY poetry.lock pyproject.toml ./
RUN poetry install --no-dev --no-root
COPY fw_cli fw_cli
RUN test -n "${CI_COMMIT_TAG:-}" \
        || poetry version "$(poetry version -s)+${KEY_COMMIT:-dev}"; \
    poetry install --no-dev; \
    fw-beta --completion >/etc/bash_completion.d/fw-beta
ENV FW_INIT="test -z \"\${FW_CLI_API_KEY:-}\" || fw-beta login"
