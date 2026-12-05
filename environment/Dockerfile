FROM mirror.gcr.io/library/debian:13-slim@sha256:a72b4433de1cf7d6bae0c4cee74d0547f58601a643b3375f070c51600d63b6b2
RUN apt-get update -qq && apt-get install -y --no-install-recommends \
    ca-certificates curl git python3 python3-pip python3-venv ripgrep socat sqlite3 \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.lock /opt/requirements.lock
RUN python3 -m venv /opt/venv && /opt/venv/bin/python -m pip install \
    --disable-pip-version-check --no-deps -r /opt/requirements.lock
ENV PATH="/opt/venv/bin:/usr/local/bin:/usr/bin:/bin"
ENV PIP_DISABLE_PIP_VERSION_CHECK=1
