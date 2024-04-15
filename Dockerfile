FROM flywheel/python:main.f87e1ce3
WORKDIR /src
# intentionally run as root for file access on bind-mounts (utility image)
# hadolint ignore=DL3002
USER root
RUN apt-get update; \
    apt-get install -y --no-install-recommends bash-completion; \
    echo ". /etc/bash_completion" >>~/.bashrc; \
    rm -rf /var/lib/apt/lists/*
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN pip install --no-cache-dir --no-deps -e .; \
    fw-beta --completion >/etc/bash_completion.d/fw-beta
ENV FW_INIT="test -z \"\${FW_CLI_API_KEY:-}\" || fw-beta login"
