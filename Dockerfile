# ── Stage 1: Python backend ──────────────────────────────────────────────
FROM python:3.13-slim AS backend

# OCI labels
LABEL org.opencontainers.image.title="pharma-api"
LABEL org.opencontainers.image.description="Pharma Voice AI Agent backend"
LABEL org.opencontainers.image.version="1.0.0"

WORKDIR /app

# ── Dependencies (layer cached) ─────────────────────────────────────────
COPY requirements.txt .
RUN apt-get update && apt-get install -y --no-install-recommends \
    libportaudio2 \
    libsndfile1 \
    gcc \
    && pip install --no-cache-dir -r requirements.txt \
    && apt-get purge -y gcc \
    && apt-get autoremove -y --purge \
    && rm -rf /var/lib/apt/lists/*

# ── App code ─────────────────────────────────────────────────────────────
COPY app/ ./app/
COPY tests/ ./tests/
COPY evals/ ./evals/
COPY setup_data.py .

# ── Data (optional – mounted as volume at runtime) ──────────────────────
RUN mkdir -p /app/data/structured /app/data/unstructured /app/data/chroma_db \
    /app/audit_logs /app/archive

# ── Entrypoint ───────────────────────────────────────────────────────────
COPY entrypoint.sh .
RUN chmod +x entrypoint.sh

# ── User ─────────────────────────────────────────────────────────────────
RUN groupadd -r pharma && useradd -r -g pharma pharma \
    && chown -R pharma:pharma /app
USER pharma

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python3 -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1

ENTRYPOINT ["./entrypoint.sh"]


# ── Stage 2: Frontend build ──────────────────────────────────────────────
FROM node:22-alpine AS frontend-builder

WORKDIR /frontend

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --legacy-peer-deps || npm install --legacy-peer-deps

COPY frontend/ ./
RUN npm run build


# ── Stage 3: Production frontend (nginx) ──────────────────────────────────
FROM nginx:1.27-alpine AS frontend

LABEL org.opencontainers.image.title="pharma-frontend"
LABEL org.opencontainers.image.description="Pharma Voice AI Agent frontend"
LABEL org.opencontainers.image.version="1.0.0"

COPY --from=frontend-builder /frontend/.next /usr/share/nginx/html
COPY frontend/nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 3000

CMD ["nginx", "-g", "daemon off;"]
