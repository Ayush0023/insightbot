# One image with the API and the built React app. Works on Render, Hugging Face Spaces or your laptop.
# Build: docker build -t insightbot .
# Run:   docker run -p 8000:8000 --env-file backend/.env insightbot

FROM node:22-slim AS frontend
WORKDIR /fe
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    FRONTEND_DIST=/app/static DATA_DIR=/app/data PORT=8000
WORKDIR /app
COPY backend/requirements.txt ./
RUN pip install -r requirements.txt
COPY backend/ ./
COPY --from=frontend /fe/dist ./static
RUN useradd -m -u 1000 app && mkdir -p /app/data && chown -R app /app
USER app
EXPOSE 8000
# Listens on $PORT (Render sets it). --proxy-headers/--forwarded-allow-ips: behind Render's HTTPS proxy, redirects keep https.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips '*'"]
