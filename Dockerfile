# Dharatal: review engine, API and workbench in one image.

FROM node:22-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --ignore-scripts
COPY web/ ./
RUN npm run build

FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DHARATAL_DATA_DIR=/var/data \
    DHARATAL_WEB_DIR=/app/web/dist \
    PORT=10000
WORKDIR /app
COPY engine/pyproject.toml /app/engine/
COPY engine/dharatal /app/engine/dharatal
RUN pip install /app/engine
COPY --from=web /web/dist /app/web/dist
RUN mkdir -p /var/data
EXPOSE 10000
CMD ["sh", "-c", "exec dharatal serve --host 0.0.0.0 --port ${PORT}"]
