# BookWise backend — the existing FastAPI application and its fitted models.
# Build context is the repository root:  docker build -t bookwise-backend:12 .
FROM python:3.11-slim

# Same single-threaded BLAS configuration as the validated local backend.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    OPENBLAS_NUM_THREADS=1

WORKDIR /app

# Dependencies first so source edits do not invalidate the package layer.
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Application source, then the immutable datasets the models are fitted from
# at startup. No virtual environment, no caches, no local SQLite database.
COPY src/ ./src/
COPY data/ ./data/

# Non-root runtime user. The writable account database lives on a separate
# volume so it is never mixed with the dataset directory above.
RUN useradd --system --create-home --uid 10001 bookwise \
    && mkdir -p /var/lib/bookwise \
    && chown bookwise:bookwise /var/lib/bookwise

COPY docker/healthcheck.py /usr/local/bin/healthcheck.py

USER bookwise

# Account storage default; docker-compose.yml keeps this on the bookwise-data
# volume so users, sessions, preferences, history and ratings survive restarts.
ENV BOOK_CROSSING_ACCOUNT_DB=/var/lib/bookwise/bookwise.db

EXPOSE 8000

# Models take ~140s locally (and potentially longer on slower cloud VMs) to fit
# on startup: a conservative start period keeps a valid boot from being recorded
# as a failure, and the probe only passes once /health/ready returns 200.
HEALTHCHECK --interval=15s --timeout=5s --start-period=240s --retries=6 \
  CMD ["python", "/usr/local/bin/healthcheck.py"]

CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
