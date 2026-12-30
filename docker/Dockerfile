FROM python:3.11-slim

# see: https://testdriven.io/blog/dockerizing-django-with-postgres-gunicorn-and-nginx/
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

RUN addgroup --gid 1000 app && \
    adduser --uid 1000 --gid 1000 --disabled-password --gecos "" app

WORKDIR /workspace

RUN apt-get update && apt-get install -y \
    build-essential \
    ffmpeg \
    curl \
    sudo \
    git \
    && rm -rf /var/lib/apt/lists/* \
    && echo "app ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/app \
    && chmod 440 /etc/sudoers.d/app

COPY app/requirements.api.txt /workspace/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

RUN chown -R app:app /workspace

User app
