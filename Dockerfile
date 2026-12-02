# ==============================================================================
# Dockerfile for MARKETMIND AI Backend
# Python 3.10+ Multi-Stage Production Container
# ==============================================================================

FROM python:3.10-slim AS builder

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    git \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml requirements.txt* ./

RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir \
    fastapi \
    uvicorn[standard] \
    pydantic \
    pydantic-settings \
    sqlalchemy[asyncio] \
    alembic \
    asyncpg \
    psycopg2-binary \
    aiosqlite \
    redis \
    httpx \
    websockets \
    pandas \
    numpy \
    scipy \
    scikit-learn \
    python-jose \
    passlib[bcrypt] \
    bcrypt \
    python-multipart \
    pypdf \
    python-docx \
    rank-bm25 \
    pytz \
    email-validator \
    openai

# Final Runtime Image
FROM python:3.10-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /usr/local/lib/python3.10/site-packages /usr/local/lib/python3.10/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

COPY src/ ./src/
COPY alembic/ ./alembic/
COPY alembic.ini .
COPY scripts/ ./scripts/
COPY .env.example .env

ENV PYTHONPATH=/app/src
ENV PYTHONUNBUFFERED=1

EXPOSE 8000

CMD ["uvicorn", "marketmind.main:app", "--host", "0.0.0.0", "--port", "8000"]
