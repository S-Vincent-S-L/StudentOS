# Environment and integrations

Local terminal runs read exported environment variables. Docker Compose reads the private .env file. Configure the API and worker with the same database, origin and provider secrets. Keep secrets in the host's secret manager and outside version control. Preserve the encryption key separately from database backups.

| Variable | Meaning |
|---|---|
| APP_ORIGIN | Exact public origin, including scheme and port. Local default is http://127.0.0.1:8000. HTTPS is required on public hosts. Use this same address in your browser. |
| APP_ENV | Set to production for startup checks requiring HTTPS, PostgreSQL and SMTP. |
| STUDENTOS_DB | SQLite path. Defaults to var/studentos.db under the project. |
| DATABASE_URL | PostgreSQL connection URI. Takes precedence over the SQLite path. Install requirements-production.txt. Use SSL for remote databases. |
| DB_PASSWORD | Compose database bootstrap password. Supply the matching URL-encoded password in DATABASE_URL. |
| SMTP_HOST, SMTP_PORT | SMTP relay with STARTTLS. Port defaults to 587. |
| SMTP_USER, SMTP_PASSWORD, MAIL_FROM | SMTP credentials and sender address. The email sender must be verified with the relay. |
| INSTITUTION_DOMAIN, INSTITUTION_NAME | Optional exact email domain that verified accounts can use to join a shared student workspace. Matching addresses join as students; admin rights still require an administrator invitation. |
| INSTITUTION_JOIN_CODE | Optional shared student join code for other verified email addresses. Anyone who receives it can join as a student; keep it in the host's secret settings, not in source control. |
| PROMOTION_UPI_ID | Public UPI ID encoded in the event-promotion QR. Leave unset until the institution chooses its payment account. The QR has no preset amount. |
| PROMOTION_PAYEE | Optional payee label in the UPI QR; the UPI app may show the registered account name instead. |
| MAIL_MODE, MAIL_DIR | Set MAIL_MODE=file only for loopback development. MAIL_DIR defaults to var/mail. Message files contain one-time links. |
| GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET | Web application credentials from the Google Cloud project with Gmail API enabled. |
| MICROSOFT_CLIENT_ID, MICROSOFT_CLIENT_SECRET | Microsoft Entra web app credentials. The adapter supports organizational accounts. |
| TOKEN_KEY | Fernet encryption key for refresh tokens. Generate once with the command below. Key loss requires reconnecting accounts. |
| TEAMS_TENANT, TEAMS_TEAM, TEAMS_CHANNEL, TEAMS_INSTITUTION | Restrict channel ingestion to one approved tenant, team, channel and internal institution ID. The administrator can find their institution ID at /api/auth/me while signed in. |
| AI_API_KEY, AI_MODEL | Optional OpenAI credentials and a Chat Completions model supporting JSON objects. A student explicitly chooses whether to send the selected message. Processing may incur charges. Rule-based classification has no model cost. |
| AI_DAILY_LIMIT | Maximum AI requests per user per day. Defaults to five. Failed attempts count. Configure a provider-side budget as well. |
| TEST_POSTGRES_URL | Dedicated disposable PostgreSQL database for the integration suite. The test account needs schema creation privileges. |
| BROWSER_EXECUTABLE | Optional path to an installed Chromium for the browser suite. Defaults to Playwright's downloaded Chromium. |

Generate TOKEN_KEY in a private terminal with the project environment active.

```sh
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

## Google

Enable Gmail API in the Google Cloud project. Set up the OAuth consent screen, authorized test users and a Web application OAuth client. Register the literal public APP_ORIGIN followed by `/api/integrations/google/callback`. Request delegated gmail.readonly. Restricted Gmail data may require provider verification and institutional review before release. Login and provider connection are separate steps. Authorization uses state and PKCE. The worker imports inbox subjects, sender information and snippets. Initial pages capture a history baseline. Later runs use history IDs for added messages. Expired history requires a new baseline.

[Google web server authorization](https://developers.google.com/identity/protocols/oauth2/web-server) · [Gmail synchronization](https://developers.google.com/workspace/gmail/api/guides/sync)

## Outlook and Teams

Register an Entra **Web** application with organizational account support. Add the exact redirect URI `APP_ORIGIN/api/integrations/microsoft/callback` for Outlook. Request delegated User.Read, Mail.Read and offline_access. The mail worker imports inbox previews, sender, timestamps and web links. Persisted nextLink and deltaLink values track each folder's progress.

For the optional Teams channel, register `APP_ORIGIN/api/integrations/teams/callback` on the same app. Ask the tenant administrator to approve delegated ChannelMessage.Read.All for the app and configure all four TEAMS variables. The signed-in work/school account must be allowed to read the channel. The integration reads top-level messages in the configured channel. It does not read private chats or crawl other teams.

[Microsoft authorization code flow](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-auth-code-flow) · [Outlook delta queries](https://learn.microsoft.com/en-us/graph/delta-query-messages) · [Teams channel permissions](https://learn.microsoft.com/en-us/graph/api/channel-list-messages?view=graph-rest-1.0)

## Operational behavior

Connections shows setup-required, disconnected, last completed sync and errors. The worker refreshes credentials server-side, claims work using a timed lease, commits one page with its checkpoint, and retries failures with backoff. Repeated pages upsert by connection and external ID. Removing a connection deletes its local credential and stops future reads. Prior imports remain available for personal use and account export. Provider-side grants can be revoked in the provider's account settings. No code sends email through the user's connected mailbox. WhatsApp capture is manual.

## Event promotion requests

Signed-in students can apply to promote an event from Announcements. StudentOS emails the application to verified administrators at that institution; it does not store the application or provide a review queue. Administrators negotiate the price by email. After the price is confirmed, the applicant can scan the no-amount UPI QR shown on Announcements and enter that agreed amount. Campus events displays only published events. StudentOS does not collect or verify payments. The QR appears only after `PROMOTION_UPI_ID` is configured.

When `INSTITUTION_DOMAIN` and `INSTITUTION_NAME` are set, verified signups at that exact domain join one shared workspace as students. Existing personal accounts at that domain can join from Settings. They cannot gain admin access through domain matching; an institution administrator invitation is still required for admin rights.

When `INSTITUTION_JOIN_CODE` is set, other verified email accounts can enter the shared code during signup or from Settings. It grants student membership only. Rotate or remove it if it is shared more widely than intended.
