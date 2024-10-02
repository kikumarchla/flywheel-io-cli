FROM flywheel/python:3.11-debian AS base
SHELL ["/bin/bash", "-euxo", "pipefail", "-c"]
WORKDIR /src
ENV FW_INIT="test -z \"\${FW_CLI_API_KEY:-}\" || fw-beta login" \
    PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/opt/bin:/venv/bin
RUN apt-get -yq update; \
    apt-get -yq install --no-install-recommends bash-completion git; \
    echo ". /usr/share/bash-completion/bash_completion" >>~/.bashrc; \
    rm -rf /var/lib/apt/lists/*
COPY requirements.txt ./
RUN uv pip install -rrequirements.txt

FROM base AS dev
RUN apt-get -yq update; \
    apt-get -yq install --no-install-recommends cargo curl make xz-utils zip; \
    rm -rf /var/lib/apt/lists/*; \
    uv pip install gsutil poetry
COPY requirements-dev.txt ./
RUN uv pip install -rrequirements-dev.txt
COPY . .
RUN uv pip install --no-deps -e.; \
    fw-beta --completion >/etc/bash_completion.d/fw-beta

FROM base
COPY . .
RUN uv pip install --no-deps -e.; \
    fw-beta --completion >/etc/bash_completion.d/fw-beta
USER flywheel
