FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml .
COPY lifecanvas lifecanvas
RUN pip install --no-cache-dir . && useradd --uid 10001 --create-home app && mkdir /data && chown app:app /data
USER app
ENV LC_DB=/data/lifecanvas.db PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["uvicorn","lifecanvas.api:app","--host","0.0.0.0","--port","8000"]
