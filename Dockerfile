FROM flywheel/python:3.12 as base
SHELL ["/bin/bash", "-euxo", "pipefail", "-c"]
WORKDIR /src
RUN apk --no-cache add bash-completion; \
    echo ". /usr/share/bash-completion/bash_completion" >>~/.bashrc; \
    rm -rf /var/lib/apt/lists/*
COPY requirements.txt ./
RUN uv pip install --no-cache --system -r requirements.txt
COPY . .

FROM base as dev
COPY requirements-dev.txt ./
RUN uv pip install  --no-cache --system --no-deps -r requirements-dev.txt

FROM base as prod
RUN uv pip install --no-cache --system --no-deps -e .; \
    fw-beta --completion >/etc/bash_completion.d/fw-beta
ENV FW_INIT="test -z \"\${FW_CLI_API_KEY:-}\" || fw-beta login"
USER flywheel
