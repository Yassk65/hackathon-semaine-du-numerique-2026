FROM node:24-bookworm-slim AS frontend
WORKDIR /build
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN node scripts/fetch-models.mjs && npm run build

FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1
WORKDIR /srv/backend
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY backend/config ./config
COPY backend/scripts ./scripts
COPY --from=frontend /build/dist /srv/frontend/dist
CMD ["sh", "-c", "exec uvicorn app.production:create_production_app --factory --host 0.0.0.0 --port \"${PORT:-10000}\""]
