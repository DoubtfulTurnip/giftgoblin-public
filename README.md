# GiftGoblin

GiftGoblin is a self-hosted web app for wishlists, gift reservations, groups, Secret Santa, and price tracking. It ships a React frontend, a FastAPI backend, and a background worker. The signed Android app is provided in GitHub Releases.

## Android app

Download the signed APK and its SHA-256 checksum from [Releases](../../releases). Install it on Android 7 or later, then enter your own GiftGoblin server HTTPS address. The app checks available login methods and offers local login or single sign-on according to your server configuration. A valid, device-trusted TLS certificate is required, including for private network servers. No private deployment address or Firebase configuration is bundled.

For Android connectivity, the server must allow the exact CORS origin `https://localhost`; do not use wildcard origins. For OIDC, configure the existing Android callback `giftgoblin://oauth/callback` and use the system browser. The app is a separate installation from earlier deployment-specific APKs; if both are installed Android may prompt you to choose the app that initiated login. Remote push notifications are not included in this generic edition; in-app and email notifications remain available.

The Android APK is built unsigned in a GitHub-hosted job and signed in a separate release-only job after a versioned main merge. Routine PRs never use signing keys. Prepare a versioned change with `python scripts/prepare_release.py prepare MAJOR.MINOR.PATCH path/to/release-notes.md` before submitting a source-changing PR.

## Start from source

Requires Docker Engine and Docker Compose v2. Copy the settings template, then set a new database password and application secret before starting:

    cp .env.example .env
    docker compose up --build -d
    docker compose ps

For a local install, open http://localhost:8080. The backend health endpoint is http://localhost:8001/health. The first-run setup page lets you configure the instance. Keep the local ports bound to loopback, and do not expose a fresh instance until initial setup is complete.

For a remote deployment, set the exact externally reachable HTTPS frontend and API URLs in .env and put the service behind your own reverse proxy. If using an external identity provider, register the callback URI for your deployment. No identity provider, email sender, push credentials, or scraper service keys are bundled. Keep credentials and deployment-specific settings outside source control. The default avatar and fonts load locally; custom image URLs may still contact the host you choose. Product checks and exchange rates use external services as applicable.

The Postgres and Redis storage are managed by Compose. Back up the database and your secrets before upgrades; never remove the database volume as part of a routine restart.

## Single sign-on and account recovery

Web and Android sign-in use the OAuth authorization code flow with S256 PKCE. A current browser must be served from a secure HTTPS origin (or a browser-trusted loopback origin for development). Register the exact existing web redirect URI and, if used, Android app redirect URI with the identity provider. A sign-in started before an upgrade must be restarted.

A previously linked account signs in using its configured provider name and stable `sub` claim. Never switch to a different identity provider or rename the provider label in an existing deployment without planning the identity migration. A different subject cannot inherit a previously linked account, even if the provider returns the same email. Existing linked users keep their stored email and permissions if the provider email changes. Disabled accounts cannot sign in.

New accounts must receive `email_verified: true` from the configured identity provider. Ensure the provider's genuine verification policy supplies this claim; do not configure an unconditional claim merely to bypass verification. Existing local-only accounts are not automatically linked by email. If the administrator has explicitly reviewed ownership of legacy local accounts and trusts the provider's email verification, the deployment-only `OAUTH_ALLOW_VERIFIED_EMAIL_LINKING=true` setting temporarily allows an unbound, active account to link on an exact verified email. It never overwrites an existing provider/subject link. Leave this setting false by default, supervise the migration, and disable it afterward. Users should otherwise sign in locally or contact the administrator for a planned identity migration.

Before upgrading an OAuth-only deployment, preserve a verified database backup and ensure an active administrator already has the same provider/subject binding or retains an enabled local password recovery path. Do not switch provider configuration during the upgrade. Existing native clients that already implement S256 and submit their verifier remain supported; web clients must reload the updated frontend. Test sign-in with an existing administrator before retiring the previous images.

## Development

    cd frontend
    npm ci
    npm run build

Run backend tests with Python 3.12, the dependencies in backend/requirements-dev.txt, and an isolated local Redis instance. See LICENSE for the MIT terms.

## Release scope

This repository ships web source. GitHub-hosted CI validates the frontend build and backend tests without deployment credentials. It does not publish images or Android packages. The included icon and wordmark were created for this source release and are covered by the repository licence.

The optional manual image workflow builds and scans the three images for the backend, frontend and worker. It publishes immutable revision tags only if all runtime image scans pass; check the workflow status for availability. Until the packages are published, use the source Compose instructions.

The production images use PostgreSQL only; the Docker test target retains SQLite for local in-memory tests.


### Ending Secret Santa and email digests

Organisers can select **End event** and confirm to close a Secret Santa without deleting history.
Joining, reveals and guest wishlist sharing close. At creation or when editing details, select
**End automatically on Christmas Day** and the year. The event closes after 25 December
in the organiser's saved profile timezone (UTC if unset); existing events are not enrolled
automatically. The worker checks for due endings every five minutes.

Price-check warnings, paused watches, price drops, fetch-tier status and new admin feedback
reports are queued in a durable per-account daily digest. It is eligible for delivery at noon
UTC; the worker checks at 15 minutes past each hour and retries failed deliveries, with
deduplication and current account/watch-access checks. The digest contains all update titles;
very large digests abbreviate the remaining details. Birthday reminders are also grouped per
recipient, while existing daily wishlist updates, monthly broken-link summaries and reservation
expiry emails keep their original cadence and recipient preferences. Sign-in/recovery codes,
invitations, explicit link requests and other time-sensitive transactional messages remain immediate.
