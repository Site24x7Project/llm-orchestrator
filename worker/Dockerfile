# worker/Dockerfile
FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy worker requirements first for caching
COPY worker/requirements.txt /app/worker/requirements.txt
RUN pip install --no-cache-dir -r /app/worker/requirements.txt

# Copy entire repo (build context is repo root -> '..' in docker-compose)
COPY . /app

# Ensure Python can import top-level packages (api, worker)
ENV PYTHONPATH=/app

# Run the worker as a package so relative imports work
CMD ["python", "-u", "-m", "worker.worker"]
