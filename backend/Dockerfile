# =============================================================================
# backend/Dockerfile
# Rigpa-v3 backend image
# Build: podman build -t localhost/rigpa-backend:latest -f backend/Dockerfile .
# =============================================================================
FROM docker.io/library/python:3.12-slim

# System deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    libpq5 \
    libbluetooth-dev \
    && rm -rf /var/lib/apt/lists/*

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

# Copy dependency manifests first for layer caching
COPY backend/pyproject.toml backend/uv.lock* ./

# Install dependencies (no dev extras)
RUN uv sync --frozen --no-dev

# Copy source
COPY backend/src ./src

# Copy neurolink plugin if present
COPY plugins/ /plugins/
RUN if [ -d /plugins/neurolink ]; then \
      uv pip install -e /plugins/neurolink; \
    fi

# Runtime
ENV PYTHONPATH=/app/src
ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8000

CMD ["uvicorn", "rigpa_lms.main:app", "--host", "0.0.0.0", "--port", "8000"]
