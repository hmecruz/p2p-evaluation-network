# Use official Python image
FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Copy requirements and install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the entire app
COPY . .

# Expose P2P and Flask ports (change as needed)
EXPOSE 5000 9000

# Default command can be overridden in docker-compose
CMD ["python", "-m", "app.main"]
