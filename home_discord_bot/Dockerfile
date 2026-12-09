# Supervisor 2026.04+ no longer passes BUILD_FROM: set FROM explicitly and pin it.
FROM ghcr.io/home-assistant/base-python:3.12-alpine3.22

WORKDIR /app
COPY requirements.txt .
RUN python3 -m venv /opt/venv \
 && PIP_EXTRA_INDEX_URL= /opt/venv/bin/pip install --no-cache-dir -r requirements.txt
COPY bot ./bot
COPY run.sh /run.sh
RUN chmod +x /run.sh

LABEL io.hass.type="app" io.hass.arch="amd64"
CMD ["/run.sh"]
