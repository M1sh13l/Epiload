# EpiLoad Platform: one image = React build served by FastAPI. PostgreSQL via DATABASE_URL.
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 EPILOAD_FRONTEND_DIST=/app/frontend/dist
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/epiload ./epiload
COPY backend/frozen ./frozen
COPY backend/selected_models ./selected_models
COPY backend/seed_data ./seed_data
COPY --from=web /web/dist /app/frontend/dist
RUN useradd -r -u 10001 epiload && mkdir -p /app/backend/runtime && chown epiload /app/backend/runtime
USER epiload
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/health')"
# One worker keeps the in-process login rate limiter exact; the scheduler is safe with more (advisory lock).
CMD ["sh", "-c", "python -m uvicorn epiload.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers"]
