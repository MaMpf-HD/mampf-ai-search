FROM python:3.11-slim

# see: https://testdriven.io/blog/dockerizing-django-with-postgres-gunicorn-and-nginx/
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /workspace

RUN apt-get update && apt-get install -y \
    build-essential \
    ffmpeg \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY app/requirements.txt /workspace/
RUN pip install --no-cache-dir -r requirements.txt
