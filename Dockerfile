FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MTGATHER_DATA=/data \
    MTGATHER_ARCHIVE=/data/logs \
    MTGATHER_LOG=/mtga/Player.log

WORKDIR /app

RUN pip install --no-cache-dir "django>=6.0.2" gunicorn whitenoise

COPY . .

RUN chmod +x docker/entrypoint.sh

EXPOSE 8010

ENTRYPOINT ["/app/docker/entrypoint.sh"]
