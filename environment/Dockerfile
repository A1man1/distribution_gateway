# Firmware release-publishing task image.
# Base image digest supplied pre-pinned by the orchestrator spec.
FROM node:20-slim@sha256:2cf067cfed83d5ea958367df9f966191a942351a2df77d6f0193e162b5febfc0

# --------------------------------------------------------------------
# System dependencies
# --------------------------------------------------------------------
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        asciinema \
        build-essential \
        ca-certificates \
        openssl \
        python3 \
        python3-pip \
        tmux \
    && rm -rf /var/lib/apt/lists/*

# --------------------------------------------------------------------
# Python verifier dependencies
# --------------------------------------------------------------------
RUN pip install --no-cache-dir --break-system-packages \
        pytest==8.4.1 \
        pytest-json-ctrf==0.3.5 \
        requests==2.32.3 \
        duckdb==1.1.3

# --------------------------------------------------------------------
# Application
# --------------------------------------------------------------------
WORKDIR /app

# Copy dependency manifests first (better Docker layer caching)
COPY package*.json ./

# Install Node dependencies once for the entire repository.
# npm ci is preferred when package-lock.json exists.
RUN if [ -f package-lock.json ]; then \
        npm ci --no-audit --no-fund; \
    else \
        npm install --no-audit --no-fund; \
    fi

# --------------------------------------------------------------------
# Copy project
# --------------------------------------------------------------------
COPY  . .


# --------------------------------------------------------------------
# Generate signing certificates
# --------------------------------------------------------------------
RUN mkdir -p \
        /app/environment/app/keys/current \
        /app/environment/app/keys/revoked \
 && openssl req -x509 -newkey rsa:2048 -nodes -sha256 -days 3650 \
      -keyout /app/environment/app/keys/current/current.key.pem \
      -out    /app/environment/app/keys/current/current.cert.pem \
      -subj "/CN=fw-signing-2026-current/O=ReleaseEng/C=US" \
 && openssl req -x509 -newkey rsa:2048 -nodes -sha256 -days 3650 \
      -keyout /app/environment/app/keys/revoked/revoked.key.pem \
      -out    /app/environment/app/keys/revoked/revoked.cert.pem \
      -subj "/CN=fw-signing-2025-revoked/O=ReleaseEng/C=US" \
 && chmod -R a+rX /app/environment/app/keys

# --------------------------------------------------------------------
# Runtime
# --------------------------------------------------------------------
WORKDIR /app/environment

ENV NODE_ENV=production

CMD ["/bin/bash"]