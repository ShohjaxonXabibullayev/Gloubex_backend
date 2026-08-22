FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Install python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Copy project files
COPY . .

# Expose FastAPI port
EXPOSE 8000

# Start FastAPI application.
#
# `--forwarded-allow-ips=*` is required, not cosmetic: nginx terminates TLS on
# the host and proxies in over the Docker bridge, so the peer address uvicorn
# sees is the gateway (172.18.0.1), not 127.0.0.1. With uvicorn's default trust
# list of 127.0.0.1 it discards nginx's `X-Forwarded-Proto: https`, leaves the
# request scheme as http, and every absolute URL the app builds comes out as
# `http://gloubex.uz/...` — which the browser then blocks as mixed content on an
# https page. That is what stripped the admin panel's CSS down to bare HTML.
#
# The wildcard is safe here because port 8000 is published only on 127.0.0.1
# (see docker-compose.yml), so nginx is the sole route in — nothing untrusted
# can reach uvicorn to forge the header.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4", \
     "--proxy-headers", "--forwarded-allow-ips=*"]
