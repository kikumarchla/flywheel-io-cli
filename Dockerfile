FROM flywheel/python:master.27637f21 AS base
WORKDIR /src
COPY poetry.lock pyproject.toml ./
RUN poetry install --no-dev --no-root
COPY fw_cli fw_cli
RUN test -n "${COMMIT_TAG:-}" || \
    sed -Ei "s/version = \"([^\"]*)\"/version = \"\1+${COMMIT:-dev}\"/" pyproject.toml; \
    poetry build -f wheel; \
    pip --no-cache-dir install /src/dist/*.whl

FROM flywheel/python:master.27637f21
ARG PYSITE=/usr/local/lib/python3.9/site-packages
COPY --from=base $PYSITE $PYSITE
COPY entrypoint.sh /entrypoint.sh
ENTRYPOINT ["/entrypoint.sh"]
CMD ["bash"]
