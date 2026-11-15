# Online Compiler

Standalone deployment copy of the existing Oracle SQL/PLSQL compiler. Source project remains unchanged.

## Scope

Retains the existing Oracle editor/terminal, results, object browser, history, saved connections, themes and compiler preferences. FreeSQL and administrator-approved Oracle database hosts are the execution targets. Classroom dashboards, daily tasks, tests, assignments, attendance, native language compilers and remote teacher control have no mounted routes. The original isolated project checker is available as File checker, with its sandbox prerequisites. Underlying shared model definitions, migrations and some helper modules remain for compatibility; this is not a new minimal schema.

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

Open http://localhost:8000. Initial access uses the superuser created above. Create account and Forgot password are available. Public registration verifies email before activating the account; configure a transactional email provider as described in ACCOUNT_FEATURES.md. Create additional accounts with `python manage.py create_compiler_user USERNAME`; the password is prompted privately. An account management UI is a follow-up. Change portal passwords at `/accounts/password/`.

Portal records use Neon/PostgreSQL when DATABASE_URL is set. Local development can use SQLite under runtime/. Production refuses to start without durable PostgreSQL storage. This is not a database execution target: practice commands only go to Oracle. Saved SQL files and uploaded media also use the portal database. Keep encrypted backups and preserve the security keys. Never put portal metadata in a user's practice schema. Retaining the old models means migrations create unused classroom tables too.

## FreeSQL and local Oracle

Use Schema Connection Details from https://freesql.com, including its schema password (not the Oracle website password). Add its exact host to ORACLE_ALLOWED_HOSTS. Validate supported SQL/PLSQL and schema privileges with a real account before launch. No FreeSQL credentials are included.

The existing connection dialog accepts an Oracle connect string. Add exact local/VPN database hosts to ORACLE_ALLOWED_HOSTS. A cloud backend cannot reach a visitor's localhost or LAN directly. Use a private VPN for a managed lab. A per-user local connector is not included in this first extraction. Do not expose the database listener publicly.

## Security

Portal passwords use Django Argon2 hashes. Saved Oracle passwords use Fernet authenticated encryption with a separate DB_CREDENTIALS_ENCRYPTION_KEY. Keep both keys in the host secret store and back them up separately from data. This is a fresh deployment: no original accounts, saved passwords, database files, private certificates, environment files or Git history were copied. Leave Save connection unchecked to avoid persistent database-password storage.

HTTPS, explicit hosts and production secrets are required for deployment. Only trust proxy HTTPS headers behind a proxy which overwrites incoming forwarded headers. API authentication and a basic process-local login limiter are enabled. Use a reverse-proxy rate limiter for public deployment, especially when the proxy masks client IPs. Existing Oracle execution limits and restrictions are retained. This extraction is not a completed security audit.

## GitHub and deployment

This repository is ready to initialize locally and publish to a PRIVATE GitHub repository. GitHub stores source and runs checks; GitHub Pages cannot run Django or Oracle connections.

Follow [DEPLOY_RENDER.md](DEPLOY_RENDER.md) for Render Free plus Neon Free PostgreSQL. render.yaml configures the Free web service. Configure DATABASE_URL and stable private security keys; initialize accounts from your computer. start.py applies migrations and starts one server process. Docker is also supported with the same database settings. Use exactly ONE backend process; in-memory Oracle sessions are lost on restarts. Free hosts that sleep will disconnect active sessions and can discard uncommitted work. Portal records, saved SQL files and uploaded avatars are stored externally in PostgreSQL, so they do not depend on Render disk persistence.

Cloud resources and deployment are managed separately; this storage update does not push changes or provision Neon/Render. See VALIDATION.md for checks and remaining verification.

## Compiler tab login policy

A portal cookie alone cannot open the compiler or use compiler APIs. Successful login binds a random tab-only sessionStorage key to the server session. Ordinary tab closure discards that key; opening a new tab requires portal login again. Refresh and navigation within the same tab remain supported. Browsers may copy sessionStorage when duplicating tabs or restore it through Reopen closed tab / session recovery; this browser behavior cannot be treated as a guaranteed server-observable close event. No unload-only logout is used because it is unreliable and also fires during refresh. Existing sessions must sign in again after this update.

## Backup and recovery

`python manage.py backup_compiler --output portal.backup` exports encrypted portal data. `python manage.py restore_compiler --input portal.backup --confirm-empty` restores into a separate empty migrated database using the same encryption key. See DEPLOY_RENDER.md for migration and recovery steps. No automated backup schedule is installed.

## Accounts and tools

See [ACCOUNT_FEATURES.md](ACCOUNT_FEATURES.md) for verified registration, password recovery over HTTPS email, password visibility controls, administrator-only Shared Code publishing, and the original isolated File checker setup. Portal usernames/password hashes and encrypted saved database credentials remain in the configured PostgreSQL database. The original classroom project is unchanged.
