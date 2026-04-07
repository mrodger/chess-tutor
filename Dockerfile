FROM python:3.12-slim

# Install stockfish
RUN apt-get update && \
    apt-get install -y --no-install-recommends stockfish && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Python deps
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# App source
COPY *.py ./
COPY static/ ./static/
COPY training/ ./training/

# Volume mount points
RUN mkdir -p /data /memory

CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8101", "--workers", "1"]
