FROM python:3.11-slim

WORKDIR /app

# Copy only what's needed: requirements first for caching
COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

# Copy source code excluding irrelevant files/directories
COPY app ./app
COPY config ./config
COPY README.md .
COPY openapi.yaml .

# You can copy other needed files explicitly, but avoid .env, logs, tests, etc.

CMD ["python", "-m", "app.main"]