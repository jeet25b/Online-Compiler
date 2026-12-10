# Free hosting: Render + Neon + FreeSQL

Render runs the website. Neon PostgreSQL stores portal accounts, password hashes, encrypted saved connections, settings, history, saved SQL files and uploaded avatars. FreeSQL executes practice SQL/PLSQL. The execution database and portal database are separate.

Stay on each provider's Free plan and monitor its limits. Render may sleep/restart, which closes live Oracle sessions and loses uncommitted work; stored portal records remain in Neon. Persistent storage is not a guarantee against deletion, credential/key loss, provider outages, or plan changes. Keep independent backups.

## 1. Save the code to GitHub

In GitHub Desktop choose Online-Compiler, review the changes, enter `Add persistent portal storage`, commit, and Push origin. Never include .env, runtime data, backups, or credentials. Wait for both SQLite and PostgreSQL GitHub Actions checks to pass before deployment. PostgreSQL has not been tested against your real Neon account until you create one.

## 2. Create a free Neon database

1. Open https://neon.com and sign in (GitHub login is available).
2. Stay on the Free plan. Create a project named `online-compiler`.
3. Choose a region close to your Render region where available.
4. Open Connect and copy the PostgreSQL connection string, including its TLS parameters. Prefer a direct connection for this single-process service; pooled URLs are also supported with server-side cursors disabled.
5. Store it privately as DATABASE_URL. Do not put it in a GitHub file, screenshot, chat, or browser JavaScript.

## 3. Prepare security keys and existing data

If accounts or saved connections already exist in D:\Online Compiler, keep their current DJANGO_SECRET_KEY and DB_CREDENTIALS_ENCRYPTION_KEY exactly unchanged. Changing the encryption key prevents saved passwords from being decrypted. Do not copy the original classroom project's records into this standalone deployment automatically.

For a completely new standalone deployment, generate two separate random values locally, once:

```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(64))"
```

Run this twice. Save one as DJANGO_SECRET_KEY and the other as DB_CREDENTIALS_ENCRYPTION_KEY in your private .env and Render's environment settings. Keep an independent secure copy of both. Do not regenerate them on deployments.

Before switching an existing local portal to Neon, back it up with its ORIGINAL encryption key and DATABASE_URL still unset:

```powershell
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py backup_compiler --output portal-before-neon.backup
```

The backup includes database-backed files. Older files stored on disk before this update require a separate copy/import; do not delete runtime, media or sql-files folders. No automatic deletion or transfer is performed.

## 4. Initialize Neon from your computer

In D:\Online Compiler, install the updated requirements and edit the private .env file to set DATABASE_URL to the Neon URL. Keep existing security keys unchanged. Leave WORKBENCH_DEPLOYMENT=local on your computer; Render will use production.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
```

For a new portal, create the initial account:

```powershell
.\.venv\Scripts\python.exe manage.py createsuperuser
```

To move an existing local portal instead, restore its encrypted backup into the freshly migrated Neon database BEFORE creating any users:

```powershell
.\.venv\Scripts\python.exe manage.py restore_compiler --input portal-before-neon.backup --confirm-empty
```

Do not restore into a live/nonempty database. Test recovery separately first. Existing local data and keys are not automatically uploaded by this code change.

## 5. Create the Render website

Open https://render.com and sign in with GitHub. Choose New > Blueprint, select your private Online-Compiler repository and review render.yaml. It defines a Free Python Web Service (not Static Site) and does not create a Render database. If using New > Web Service manually instead, set:

- Runtime: Python
- Plan: Free
- Build command: `pip install -r requirements.txt && python manage.py collectstatic --noinput`
- Start command: `python start.py`
- Health check: `/health/`

Set these private environment variables before deployment:

| Variable | Value |
| --- | --- |
| DATABASE_URL | Your Neon PostgreSQL connection URL with TLS parameters |
| DJANGO_SECRET_KEY | The saved, unchanged random portal secret |
| DB_CREDENTIALS_ENCRYPTION_KEY | The saved, unchanged separate encryption secret |
| WORKBENCH_DEPLOYMENT | production |
| DJANGO_DEBUG | false |
| TRUST_PROXY_HTTPS | true |
| ORACLE_ALLOWED_HOSTS | Exact FreeSQL database host(s), comma-separated; no usernames/passwords |
| PYTHON_VERSION | 3.12.12 |

Render provides RENDER_EXTERNAL_HOSTNAME; settings use it for allowed hosts and HTTPS trusted origins. For a custom domain, also set DJANGO_ALLOWED_HOSTS and CSRF_TRUSTED_ORIGINS explicitly. The proxy setting is for Render's HTTPS proxy, not direct public HTTP.

Deploy and open the HTTPS onrender.com URL. Sign in with the portal account created/restored above. Connect using your FreeSQL schema credentials. The FreeSQL website account password is different from its schema connection password.

## 6. Verify persistence before inviting users

Create a test portal account and a saved FreeSQL connection, execute a simple query, save a SQL file, then restart/redeploy the Render service. Sign in again and confirm the account, saved connection, history and SQL file remain. Verify that saved credentials actually decrypt and connect. Test both color modes and tab-close login policy. A live transaction is not expected to survive a restart.

## 7. Back up and rehearse recovery

On your computer, with the private .env pointing to Neon and the same encryption key:

```powershell
.\.venv\Scripts\python.exe manage.py backup_compiler --output portal-backup-YYYY-MM-DD.backup
```

Use a new filename each time. Store encrypted backups outside the repository and separately from the encryption key. This command backs up portal records; it does not back up tables in users' FreeSQL schemas. Schedule backups independently if desired; no backup schedule is installed by this change.

For a recovery rehearsal, create a separate EMPTY PostgreSQL database, point DATABASE_URL to that recovery database, migrate, then run restore_compiler with --confirm-empty. Preserve the source portal database. Verify recovered login and saved connection decryption. Switch the private .env back to the intended database afterward. The restore command rejects a database containing users or stored files.

## Current state

The code and tests are prepared locally. Neon and Render accounts/projects are not created by this change. No credentials were uploaded, no cloud data was migrated, and no website was deployed.

## Registration, password recovery, Shared Code and File checker

See ACCOUNT_FEATURES.md. Add a private BREVO_API_KEY (or RESEND_API_KEY) and the verified DEFAULT_FROM_EMAIL to enable account emails. No existing security key should be changed. File checker uses python-oracledb Thin mode (PROJECT_EXECUTION_BACKEND=python), without SQL*Plus. It still requires an external Oracle sandbox database with the DBA-installed isolated-schema broker, which an ordinary FreeSQL practice account cannot provide. See PYTHON_SANDBOX.md. Shared Code is readable by all portal users and publishable only by superusers.


## C/C++ browser runtime releases

Include the new C/C++ templates, native frontend scripts/CSS, and both
`online-oracle-compiler/vendor/xterm` and `vendor/clang-wasm` directories in the
release. No host compiler or C/C++ execution endpoint is required. Redeploy after
updating them; application workers index public assets and fingerprints at startup.
Preserve the COOP/COEP/CORP response headers. Verify a two-prompt C/C++ sample and
font/clipboard controls after deployment. Existing database, mail and secret-key
settings remain in place. Browser source drafts and appearance settings stay on
the current browser/device.
