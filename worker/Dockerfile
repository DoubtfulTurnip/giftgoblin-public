FROM python:3.12-alpine3.23@sha256:9a7b46da82fe49a9118e0aa7e35ac3b831aa53ad4f4ebf3e16654732bc958a62

WORKDIR /app
ENV PYTHONPATH=/app

RUN apk upgrade --no-cache && apk add --no-cache ca-certificates postgresql16-client tzdata libstdc++

# Copy requirements
COPY worker/requirements.txt .
RUN pip install --no-cache-dir --only-binary=:all: -r requirements.txt

# Copy worker code
COPY worker/ .

# Copy backend app package so worker can import shared models
COPY backend/app /app/app

CMD ["celery", "-A", "tasks", "worker", "--loglevel=info"]
