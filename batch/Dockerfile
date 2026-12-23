FROM python:3.12-slim-bookworm

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir boto3

ENV AWS_DEFAULT_REGION=us-east-1

WORKDIR /app
COPY process.py .

CMD ["python", "process.py"]