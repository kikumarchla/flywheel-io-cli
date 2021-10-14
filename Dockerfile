FROM flywheel/python:master.7f134f22
WORKDIR /src
RUN apt-get update; \
    apt-get install -y --no-install-recommends bash-completion=1:2.8-6; \
    echo ". /etc/bash_completion" >>~/.bashrc; \
    rm -rf /var/lib/apt/lists/*
COPY poetry.lock pyproject.toml ./
RUN poetry install -E all --no-dev --no-root
COPY fw_cli fw_cli
RUN test -n "${CI_COMMIT_TAG:-}" \
        || poetry version "$(poetry version -s)+${KEY_COMMIT:-dev}"; \
    poetry install -E all --no-dev; \
    fw-beta --completion >/etc/bash_completion.d/fw-beta
# TODO fix completion
# TODO docs for bind-mounting data
# TODO auto-gosu for data perms
COPY entrypoint.sh /entrypoint.sh
ENTRYPOINT ["/entrypoint.sh"]
WORKDIR "/root"
CMD ["bash"]
