FROM flywheel/python:main.23588be2
WORKDIR /src
RUN apt-get update; \
    apt-get install -y --no-install-recommends bash-completion=1:2.11-2; \
    echo ". /etc/bash_completion" >>~/.bashrc; \
    rm -rf /var/lib/apt/lists/*
COPY pyproject.toml requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY fw_cli fw_cli
RUN pip install --no-cache-dir -e .; \
    fw-beta --completion >/etc/bash_completion.d/fw-beta
ENV FW_INIT="test -z \"\${FW_CLI_API_KEY:-}\" || fw-beta login"
