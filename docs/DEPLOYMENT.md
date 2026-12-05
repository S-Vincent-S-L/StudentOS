# Deployment and recovery

## Local, staging and production

Use separate databases, domains, SMTP senders, encryption keys and OAuth clients. Local development uses SQLite. Staging should use PostgreSQL, actual email delivery, an HTTPS domain and designated test accounts. Budget separately for hosting, database capacity, backups, email volume and any enabled AI calls. The local SQLite path and rule-based classifier require no paid account.

The frontend is served by FastAPI from the web directory. Serve authenticated API and UI traffic on the same HTTPS origin. There is no Node build step or external CDN. Deployment requires a long-running web process and a separate background worker. A frontend-only static host cannot run this system.

## Container deployment

From the extracted project root, copy .env.example to .env and set permissions with the commands below.

```sh
cp .env.example .env
chmod 600 .env
```

Set a strong DB_PASSWORD and set DATABASE_URL to a PostgreSQL URI using the same password, the hostname db, port 5432, database studentos and user studentos. URL-encode the password in the URI. Set APP_ENV=production, APP_ORIGIN to your HTTPS domain, MAIL_MODE=smtp, SMTP_HOST, SMTP_PORT, MAIL_FROM and relay credentials. Add provider credentials only for approved services. For a managed database, deploy the web and worker images against its private TLS connection in place of the Compose database.

```sh
docker compose config --quiet
docker compose up --build -d
docker compose ps
docker compose exec web python -m app.admin "Your institution" "administrator@your-institution.edu"
```

Put an HTTPS reverse proxy in front of the web service's loopback port. Restrict PostgreSQL to the private network. Configure the proxy to cap request bodies at 5 MiB, enforce TLS, apply account/IP traffic limits and suppress query strings and request bodies in access logs. OAuth callback query strings can contain one-time codes. Do not expose .env, mail folders, source databases or backups over HTTP. A single web origin is supported. Origins on state-changing browser requests must match APP_ORIGIN.

API and worker both apply committed migrations at startup. A transaction and database lock prevent simultaneous schema changes. Back up and rehearse every upgrade in staging first. In production, run migrations with a restricted migration account, then limit runtime privileges to the required tables. Because the current processes check/create migration metadata at startup, verify the permission set with the actual deployment account.

## Verify a staging release

1. Run the API and worker in the same staging environment. Check /health and capture the release OpenAPI contract at /openapi.json.
2. Run the test suite against an isolated PostgreSQL database and the supplied Chromium suite. The GitHub Actions workflow includes these gates and a Docker build.
3. Register through SMTP, verify, reset the password and check that the old session expires. Use student, faculty, club and administrator accounts across two institutions.
4. Connect a designated mailbox. Send a known test message from a separate test account. Verify its provider ID, source link and preview. Run sync twice, revoke permission, reconnect, then disconnect during a pending sync. Repeat for Outlook and the approved Teams channel.
5. Create a task reminder and close the browser. Confirm the worker creates one in-app occurrence. Enable email delivery and check the relay. Exercise quiet hours and DST transitions in institution time zones.
6. Repeat the acceptance flows on desktop, tablet and mobile. Inspect keyboard navigation, contrast, search latency and multi-page inbox performance. Record the evidence in DEVELOPMENT_STATUS.md.
7. Review the dependency lock produced for your chosen deployment. Scan the release image and dependencies. Stage a restore and rollback before opening registration.

## Health and operations

Monitor HTTP availability through /health. Monitor worker process availability, the maximum time since completed sync, oldest pending mail job, notification delivery delays, queue error counts and database capacity. Audit records contain operation names and record identifiers. Provider error strings avoid token and message-body dumps. The app ships without a hosted logging or monitoring account.

The worker leases one provider page at a time. A crashed worker releases work after lease expiry. An uncertain SMTP delivery can be retried after a crash and produce duplicate email. In-app reminders have unique occurrence IDs. The worker currently polls the relational database. Benchmark larger institutions and choose an external job service if measured throughput requires one.

## Backups and rollback

SQLite development backup, from the project root:

```sh
source .venv/bin/activate
python -m app.operations studentos-backup.db
```

The command refuses an existing destination. It uses SQLite's backup API and checks integrity. To rehearse restoration, stop the development web process and worker, set STUDENTOS_DB to the restored copy in both terminals and start both processes. Verify a known account and task before switching an existing installation.

For PostgreSQL, enable encrypted automated backups and point-in-time recovery. Make an additional logical backup before changes. The following commands use PostgreSQL client tools, a source DATABASE_URL in your environment and a separate, empty RESTORE_DATABASE_URL provided by the operator.

```sh
pg_dump --format=custom --file=studentos-before-release.dump "$DATABASE_URL"
pg_restore --exit-on-error --no-owner --dbname="$RESTORE_DATABASE_URL" studentos-before-release.dump
```

For rollback, stop writes and the worker, retain the current database, restore the last compatible backup into a fresh database, point the previous application image to it, then verify memberships, private records, provider checkpoints and notification queues. Restoring an earlier snapshot can discard newer writes. Preserve the encryption key corresponding to each backup.

The SQLite backup was exercised against real stored data. Docker, PostgreSQL restore, live SMTP and provider consent require staging verification.
