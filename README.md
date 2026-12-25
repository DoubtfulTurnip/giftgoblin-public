# GiftGoblin

GiftGoblin is a self-hosted web app for wishlists, gift reservations, groups, Secret Santa, and price tracking. It ships a React frontend, a FastAPI backend, and a background worker. This web edition does not include a signed Android app.

## Start from source

Requires Docker Engine and Docker Compose v2. Copy the settings template, then set a new database password and application secret before starting:

    cp .env.example .env
    docker compose up --build -d
    docker compose ps

For a local install, open http://localhost:8080. The backend health endpoint is http://localhost:8001/health. The first-run setup page lets you configure the instance. Keep the local ports bound to loopback, and do not expose a fresh instance until initial setup is complete.

For a remote deployment, set the exact externally reachable HTTPS frontend and API URLs in .env and put the service behind your own reverse proxy. If using an external identity provider, register the callback URI for your deployment. No identity provider, email sender, push credentials, or scraper service keys are bundled. Keep credentials and deployment-specific settings outside source control. The default avatar and fonts load locally; custom image URLs may still contact the host you choose. Product checks and exchange rates use external services as applicable.

The Postgres and Redis storage are managed by Compose. Back up the database and your secrets before upgrades; never remove the database volume as part of a routine restart.

## Development

    cd frontend
    npm ci
    npm run build

Run backend tests with Python 3.12, the dependencies in backend/requirements-dev.txt, and an isolated local Redis instance. See LICENSE for the MIT terms.

## Release scope

This repository ships web source. GitHub-hosted CI validates the frontend build and backend tests without deployment credentials. It does not publish images or Android packages. The included icon and wordmark were created for this source release and are covered by the repository licence.

The optional manual image workflow builds and scans the three images for the backend, frontend and worker. It publishes immutable revision tags only if all runtime image scans pass; check the workflow status for availability. Until the packages are published, use the source Compose instructions.

The production images use PostgreSQL only; the Docker test target retains SQLite for local in-memory tests.
