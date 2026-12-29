# Ewidencja działalności nierejestrowanej. Bez zależności poza biblioteką standardową Pythona.
FROM python:3.13-slim

LABEL org.opencontainers.image.title="Ewidencja" \
      org.opencontainers.image.description="Ewidencja działalności nierejestrowanej: sprzedaż, limit kwartalny, koszty, rachunki, PIT-36" \
      org.opencontainers.image.source="https://github.com/luzikaj/ndg2027"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    EWIDENCJA_HOST=0.0.0.0 \
    EWIDENCJA_PORT=8080 \
    EWIDENCJA_DB=/data/ewidencja.db

RUN python -c "from zoneinfo import ZoneInfo; ZoneInfo('Europe/Warsaw')" \
 && useradd --system --uid 10001 --gid 0 --home-dir /app --no-create-home app \
 && mkdir -p /data && chown 10001:0 /data && chmod 0770 /data

WORKDIR /app
COPY ewidencja ./ewidencja

USER 10001
VOLUME ["/data"]
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=4s --start-period=5s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/healthz', timeout=3)" || exit 1
CMD ["python", "-m", "ewidencja"]
