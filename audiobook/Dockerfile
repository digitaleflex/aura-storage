FROM python:3.15-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /srv

# ffmpeg: media processing; libchromaprint-tools: fpcalc (LGPL, separate binary).
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg libchromaprint-tools \
    && rm -rf /var/lib/apt/lists/*

COPY audiobook/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY audiobook ./audiobook

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health/live')"

# Access log is disabled: the SSO callback carries the one-time code and the
# state in its query string, which must never be written to the logs.
CMD ["uvicorn", "audiobook.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8080", "--workers", "1", "--no-access-log"]
