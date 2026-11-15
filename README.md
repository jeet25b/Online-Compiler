# Online Compiler

Standalone deployment copy of the existing Oracle SQL/PLSQL compiler. Source project remains unchanged.

## Scope

Retains the existing Oracle editor/terminal, results, object browser, history, saved connections, themes and compiler preferences. FreeSQL and administrator-approved Oracle database hosts are the execution targets. Classroom dashboards, daily tasks, tests, assignments, attendance, project runners, native compilers and remote teacher control have no mounted routes. Underlying shared model definitions, migrations and some helper modules remain for compatibility; this is not a new minimal schema.

## Local setup (PowerShell)

```powershell
cd 'D:\Online Compiler'
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env: use two different random secrets and exact ORACLE_ALLOWED_HOSTS.
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py createsuperuser
.\.venv\Scripts\python.exe serve.py
```

Open http://localhost:8000. Initial access uses the superuser created above. Public registration is intentionally not mounted. Create additional accounts with `python manage.py create_compiler_user USERNAME`; the password is prompted privately. An account management UI is a follow-up. Change portal passwords at `/accounts/password/`.

Portal account records, password hashes, encrypted connections and history are stored in a separate SQLite metadata database under `runtime/` locally. This is not a database execution target: practice commands only go to Oracle. Deploy this directory on persistent storage and back it up securely. Never put portal metadata in a user's practice schema. Retaining the old models means migrations create unused classroom tables too.

## FreeSQL and local Oracle

Use Schema Connection Details from https://freesql.com, including its schema password (not the Oracle website password). Add its exact host to ORACLE_ALLOWED_HOSTS. Validate supported SQL/PLSQL and schema privileges with a real account before launch. No FreeSQL credentials are included.

The existing connection dialog accepts an Oracle connect string. Add exact local/VPN database hosts to ORACLE_ALLOWED_HOSTS. A cloud backend cannot reach a visitor's localhost or LAN directly. Use a private VPN for a managed lab. A per-user local connector is not included in this first extraction. Do not expose the database listener publicly.

## Security

Portal passwords use Django Argon2 hashes. Saved Oracle passwords use Fernet authenticated encryption with a separate DB_CREDENTIALS_ENCRYPTION_KEY. Keep both keys in the host secret store and back them up separately from data. This is a fresh deployment: no original accounts, saved passwords, database files, private certificates, environment files or Git history were copied. Leave Save connection unchecked to avoid persistent database-password storage.

HTTPS, explicit hosts and production secrets are required for deployment. Only trust proxy HTTPS headers behind a proxy which overwrites incoming forwarded headers. API authentication and a basic process-local login limiter are enabled. Use a reverse-proxy rate limiter for public deployment, especially when the proxy masks client IPs. Existing Oracle execution limits and restrictions are retained. This extraction is not a completed security audit.

## GitHub and deployment

This repository is ready to initialize locally and publish to a PRIVATE GitHub repository. GitHub stores source and runs checks; GitHub Pages cannot run Django or Oracle connections.

Deploy Dockerfile on a Python/container host or a VM. Mount persistent storage at /data, configure environment variables using .env.example, set WORKBENCH_DEPLOYMENT=production and HTTPS, and run migrations plus createsuperuser in that environment before serving. Use exactly ONE backend process; in-memory Oracle sessions are lost on restarts. Free hosts that sleep will disconnect active sessions and can discard uncommitted work. Free hosts without persistent disks require a different durable portal storage solution before production.

No repository has been created on GitHub and nothing has been published by this preparation step. See VALIDATION.md for checks and remaining verification.

## Compiler tab login policy

A portal cookie alone cannot open the compiler or use compiler APIs. Successful login binds a random tab-only sessionStorage key to the server session. Ordinary tab closure discards that key; opening a new tab requires portal login again. Refresh and navigation within the same tab remain supported. Browsers may copy sessionStorage when duplicating tabs or restore it through Reopen closed tab / session recovery; this browser behavior cannot be treated as a guaranteed server-observable close event. No unload-only logout is used because it is unreliable and also fires during refresh. Existing sessions must sign in again after this update.
