# Build stage
FROM node:22-alpine@sha256:1314fb30ec37592d5845e5a160d522c0e680972aa534549940b8d73bde88481a as build

WORKDIR /app

# Copy package files
COPY package.json package-lock.json ./

# Install dependencies
RUN npm ci

# Copy source code
COPY . .

# Build the application
RUN npm run build

# Production stage
FROM nginx:alpine@sha256:25a0ee122bb000ec1286aa01f6dd34c8e01fb1a2c730e723398c513093cdc2c8

# Apply all supported runtime security updates, then remove the inherited curl CLI.
# This static web runtime uses nginx and BusyBox wget for its health check.
RUN apk upgrade --no-cache \
    && apk del curl \
    && ! apk info -e curl \
    && nginx -v \
    && command -v wget

# Add runtime config template support
COPY docker-entrypoint.sh /docker-entrypoint.d/30-giftgoblin-config.sh
RUN chmod +x /docker-entrypoint.d/30-giftgoblin-config.sh

# Copy custom nginx config
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Copy built assets from build stage
COPY --from=build /app/dist /usr/share/nginx/html

# Add healthcheck
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
  CMD wget --no-verbose --tries=1 --spider http://localhost:80/ || exit 1

# Expose port
EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
