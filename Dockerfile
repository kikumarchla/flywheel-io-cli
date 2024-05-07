FROM flywheel/python:main.3ac7cc50
SHELL ["/bin/bash", "-Eeuxo", "pipefail", "-c"]
WORKDIR /src
RUN apt-get update -yq; \
    apt-get install -yq --no-install-recommends bash-completion; \
    echo ". /etc/bash_completion" >>~/.bashrc; \
    rm -rf /var/lib/apt/lists/*
COPY requirements.txt ./
RUN uv pip install --no-cache --system -r requirements.txt
COPY . .
# TODO fix completion (shell detection) on arm64
RUN uv pip install --no-cache --system --no-deps -e .; \
    fw-beta --completion >/etc/bash_completion.d/fw-beta || :
ENV FW_GOSU=false \
    FW_INIT="test -z \"\${FW_CLI_API_KEY:-}\" || fw-beta login"
