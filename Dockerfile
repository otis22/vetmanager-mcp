ARG BASE_IMAGE=ghcr.io/otis22/python:3.12-slim@sha256:d632bda0952ef8a17cd233c1f50b987c6ea31423e9b797aad792fd8f8762e336
FROM ${BASE_IMAGE} AS base

ARG UID=1000
ARG GID=1000
ARG ERROR_TRACKING_RELEASE=unknown

ENV ERROR_TRACKING_RELEASE=${ERROR_TRACKING_RELEASE}

RUN groupadd -g "${GID}" app && \
    useradd -u "${UID}" -g "${GID}" -m -s /bin/bash app

WORKDIR /app


COPY requirements/production.txt /tmp/production-requirements.txt
RUN pip install --require-hashes --timeout 120 --no-cache-dir -r /tmp/production-requirements.txt

FROM base AS production

COPY . .

RUN mkdir -p /app/data /var/log/vetmanager-mcp && \
    chown app:app /app/data /var/log/vetmanager-mcp

USER app

HEALTHCHECK --interval=30s --timeout=10s --start-period=10s --retries=3 \
    CMD python -c "import os,sys,urllib.request; sys.exit(0 if urllib.request.urlopen('http://localhost:%s/healthz' % os.environ.get('PORT','8000'), timeout=5).status == 200 else 1)" || exit 1

CMD ["python", "server.py"]

FROM base AS test

ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

COPY requirements/test.txt /tmp/test-requirements.txt
RUN pip install --require-hashes --timeout 120 --no-cache-dir -r /tmp/test-requirements.txt

RUN apt-get update && \
    apt-get install -y --no-install-recommends libatomic1 && \
    rm -rf /var/lib/apt/lists/* && \
    python -m playwright install --with-deps chromium && \
    chmod -R a+rX "${PLAYWRIGHT_BROWSERS_PATH}"

COPY . .

USER app

CMD ["python", "scripts/run_default_test_suite.py"]
