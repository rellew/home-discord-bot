# Supervisor 2026.04+ no longer passes BUILD_FROM: set FROM explicitly and pin it.
# TODO(codex): replace :latest with the current pinned tag from
# https://github.com/home-assistant/docker-base/pkgs/container/base
FROM ghcr.io/home-assistant/base:latest

RUN apk add --no-cache python3 py3-pip tzdata

WORKDIR /app
COPY requirements.txt .
RUN python3 -m venv /opt/venv \
 && /opt/venv/bin/pip install --no-cache-dir -r requirements.txt
COPY bot ./bot
COPY run.sh /run.sh
RUN chmod +x /run.sh

LABEL io.hass.type="app" io.hass.arch="amd64"
CMD ["/run.sh"]
