# Base: same official Python 3.12 slim image as the api, pinned by digest. Update both together.
FROM python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

# Send logs out immediately, and don't write .pyc cache files.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

# Install every Debian update published so far, same as api/Dockerfile (the base image lags behind Debian's fixes).
RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get upgrade -y --no-install-recommends \
 && rm -rf /var/lib/apt/lists/*

# Packages first: Docker reuses this layer when only the code changes.
COPY requirements.txt .
RUN pip install --no-cache-dir --only-binary :all: --require-hashes -r requirements.txt

# Only the application: code, page templates and styles (tests and dev tools stay out).
COPY app.py api_client.py dates.py icons.py ./
COPY templates/ templates/
COPY static/ static/

# Its own non-root user (the api uses 10001), no home and no login. A numeric ID lets Kubernetes verify runAsNonRoot.
RUN useradd --uid 10002 --no-create-home --shell /usr/sbin/nologin freshtrack-web
USER 10002

EXPOSE 8000

# gunicorn calls create_app(). SECRET_KEY and API_URL must be set at run time, or web refuses to start.
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--no-control-socket", "app:create_app()"]
