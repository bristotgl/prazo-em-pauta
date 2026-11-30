FROM docker.io/library/python:3.13-slim AS app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt

COPY src/ .

FROM app AS staticfiles
RUN DJANGO_SECRET_KEY="$(python -c 'from secrets import token_urlsafe; print(token_urlsafe(48))')" \
    python manage.py collectstatic --noinput

FROM docker.io/library/caddy:2-alpine AS proxy
COPY --from=staticfiles /app/staticfiles /srv/static
COPY deploy/Caddyfile /etc/caddy/Caddyfile

FROM app AS production
COPY requirements-production.txt .
RUN python -m pip install --no-cache-dir -r requirements-production.txt
USER 10001:10001
CMD ["gunicorn", "--no-control-socket", "--bind", "0.0.0.0:8000", "--workers", "1", "--threads", "4", "config.wsgi:application"]

FROM docker.io/library/postgres:18 AS database
COPY --chmod=755 deploy/postgres-init.sh /docker-entrypoint-initdb.d/10-application.sh

FROM app AS development
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
