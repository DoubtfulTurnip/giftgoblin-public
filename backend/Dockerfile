FROM python:3.12-alpine3.23@sha256:9a7b46da82fe49a9118e0aa7e35ac3b831aa53ad4f4ebf3e16654732bc958a62

# Build-time version info â€” injected by CI
ARG BUILD_VERSION=dev
ARG BUILD_SHA=unknown

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV BUILD_VERSION=${BUILD_VERSION}
ENV BUILD_SHA=${BUILD_SHA}

# Set work directory
WORKDIR /app

# Install system dependencies
RUN apk upgrade --no-cache && apk add --no-cache ca-certificates postgresql16-client tzdata libstdc++

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir --only-binary=:all: -r requirements.txt

# Copy application code
COPY . .

# Ensure the startup helper is executable after the full source copy
RUN chmod +x /app/docker-entrypoint.sh

# Create backups directory
RUN mkdir -p /app/backups

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=5).close()"]

# Run the application
CMD ["sh", "/app/docker-entrypoint.sh"]
