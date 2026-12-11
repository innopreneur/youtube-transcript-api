FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /build
COPY pyproject.toml README.md LICENSE ./
COPY youtube_transcript_api/ ./youtube_transcript_api/
COPY service/requirements.txt .
RUN python -m pip install --no-cache-dir . -r requirements.txt

WORKDIR /app
COPY service/app.py .
USER 65532:65532
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s \
    CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8080/health', timeout=2).close()"]
CMD ["waitress-serve", "--listen=0.0.0.0:8080", "app:app"]
