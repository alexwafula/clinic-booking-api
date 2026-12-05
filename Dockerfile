FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DJANGO_DEBUG=0

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY manage.py .
COPY appointments/ appointments/
COPY config/ config/
RUN DJANGO_SECRET_KEY=collectstatic-build-only python manage.py collectstatic --noinput \
    && groupadd --system clinic \
    && useradd --system --gid clinic clinic

ARG VCS_REF=dev
ENV CLINIC_REVISION=$VCS_REF
LABEL org.opencontainers.image.revision=$VCS_REF

USER clinic
EXPOSE 8001
CMD ["gunicorn", "--bind", "127.0.0.1:8001", "--workers", "2", "config.wsgi:application"]
