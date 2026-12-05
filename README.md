# StudentOS

StudentOS brings a student's communications, campus publications, tasks and calendar into one account. This is an independent source distribution built from scratch. It starts with an empty database. Read DEVELOPMENT_STATUS.md for the exact validation boundary.

## Run locally on a Mac

Install Python 3.12 with SQLite 3.35+ and unzip the project. From the directory containing the extracted StudentOS folder, run these commands in Terminal 1.

```sh
cd StudentOS
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
export APP_ORIGIN=http://127.0.0.1:8000
export MAIL_MODE=file
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Keep Terminal 1 running. Open http://127.0.0.1:8000 and select **Create account**. For development, the app delivers verification messages into the private local folder `var/mail`. Open the latest .eml file in VS Code and open its verification link in the browser. Click **Verify email**, then sign in. Production uses SMTP.

Open Terminal 2 in the extracted StudentOS directory. Start the background worker and keep this terminal running for reminders and provider sync.

```sh
source .venv/bin/activate
export APP_ORIGIN=http://127.0.0.1:8000
export MAIL_MODE=file
python -m app.worker
```

Use **Inbox → New message → WhatsApp** to save a real reminder. Open that message, choose **Create task**, review the due date and save it. The task appears in Tasks and Calendar. Provider credentials are optional for this workflow.

## Set up an institution

From a third terminal in the extracted StudentOS directory, run the following command with your institution and intended administrator's email.

```sh
source .venv/bin/activate
python -m app.admin "Your institution" "administrator@your-institution.edu"
```

Share the one-time code privately with that administrator. An administrator registering for the first time enters it during registration. An existing personal account can use **Settings → Join institution**. The administrator can invite students, faculty and club representatives from **Settings → Institution members**. One invitation is bound to one email and expires after seven days. A club representative also needs a club name.

## Project map

| Path | Purpose |
|---|---|
| app/ | Authentication, authorization, data access, feature APIs, provider adapters and worker |
| web/ | Responsive browser application, forms and theme tokens |
| migrations/ | Versioned relational schema |
| tests/ | API, isolation, job, adapter and Chromium workflow tests |
| /openapi.json | Machine-readable API contract served by the running application |
| docs/ARCHITECTURE.md | Prototype assessment, design choices and phased plan |
| ENVIRONMENT.md | Credentials, scopes, redirect URIs and environment configuration |
| docs/DEPLOYMENT.md | Deployment, testing, backup and rollback |
| DEVELOPMENT_STATUS.md | Acceptance evidence, limitations and release gates |

## Run checks

From the extracted StudentOS directory with the virtual environment active:

```sh
python -m unittest discover -v
python scripts/check.py
```

The syntax check uses Node 22+ for native ES modules. Run the browser suite separately:

```sh
python -m pip install -r requirements-test.txt
python -m playwright install chromium
python -m tests.browser
```

Tests use isolated databases and test mailboxes. Optional PostgreSQL tests use a new schema per test in a dedicated database supplied as TEST_POSTGRES_URL. Avoid using a production database for tests.
