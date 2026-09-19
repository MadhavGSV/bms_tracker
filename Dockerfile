# Production Dockerfile for BookMyShow Movie Show Monitor
FROM python:3.12-slim

# Prevent Python from writing .pyc and buffer stdout
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DEBIAN_FRONTEND=noninteractive

WORKDIR /app

# Install system utilities and curl for healthchecks
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    wget \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and install
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Install Playwright Firefox browser binary and OS dependencies
RUN playwright install-deps firefox && \
    playwright install firefox

# Copy application source code
COPY . .

# Expose port for the Web Dashboard
EXPOSE 8000

# Health check against the Web API
HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
  CMD curl -f http://localhost:8000/api/status || exit 1

# Default startup: runs both continuous monitoring and the Web Dashboard
CMD ["python", "main.py", "--web", "--host", "0.0.0.0", "--port", "8000"]

