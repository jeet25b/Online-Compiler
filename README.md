# Online Compiler

Standalone deployment copy of the existing Oracle SQL/PLSQL compiler. Source project remains unchanged.

## Scope

Retains the existing Oracle editor/terminal, results, object browser, history, saved connections, themes and compiler preferences. FreeSQL and administrator-approved Oracle database hosts are the execution targets. Classroom dashboards, daily tasks, tests, assignments, attendance and remote teacher control have no mounted routes. C/C++ and Python pages use the Render sandbox execution broker, with an optional browser fallback. See [Render sandbox setup](RENDER_SANDBOX_SETUP.md) for the required server configuration. The original isolated project checker is available as File checker, with its sandbox prerequisites. Underlying shared model definitions, migrations and some helper modules remain for compatibility; this is not a new minimal schema.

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

Portal records use Neon/PostgreSQL when DATABASE_URL is set. Local development can use SQLite under runtime/. Production refuses to start without durable PostgreSQL storage. This is not a database execution target: SQL practice commands go to Oracle; C/C++/Python programs execute in isolated Render sandboxes. Saved SQL files and uploaded media also use the portal database. Keep encrypted backups and preserve the security keys. Never put portal metadata in a user's practice schema. Retaining the old models means migrations create unused classroom tables too.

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


## Shared appearance, caching, and translation preparation

Shared account/dashboard assets use content-fingerprinted URLs and immutable
caching. The production WSGI entry point serves the allowlisted assets through
WhiteNoise; Django also validates fingerprinted URLs for alternate entry points.
Restart/redeploy after changing assets because fingerprints are cached per
process. Deploy code, templates and assets together, and retain old release assets
while draining workers. Existing asset URLs remain supported.

English is the only enabled language. Locale middleware, catalog paths and shared
language/direction attributes are prepared; initial shared strings are marked for
translation. Translate the remaining strings and review layouts before enabling
another language. Academic schedule timezones and account settings are unchanged.

Editor overlays skip repeated layout/style work for unchanged content and skip
hidden-tab polling. Notifications avoid overlapping requests and pause in hidden
or offline tabs. Shared navigation preserves selected versus hover states in both
themes, with keyboard focus and reduced-motion support.

Run `python manage.py test compiler_portal.tests_ui_quality` for targeted backend
checks. Run `node tests/quality-improvements.browser.cjs` for browser regressions;
install Playwright or set `PLAYWRIGHT_MODULE` to its module path, and optionally
`CHROME_PATH` to a local Chrome executable.


### C/C++ View and Edit menus

View now provides separate editor and terminal font controls: increase, decrease,
and reset (10–32 px, saved per account/language on this browser). Edit provides
Cut, Copy and Paste for the focused editor or terminal. Editor cut/paste preserves
undo history and honors read-only sessions. If clipboard permission is blocked,
a themed dialog provides manual copy/paste without deleting the source.
Regression coverage: `node tests/native-editor-controls.browser.cjs`.


### Browser C/C++ pages

C and C++ are available from the compiler navigation at `/portal/compiler/C/`
and `/portal/compiler/CPP/`. Both require the existing signed-in tab capability.
They compile and run inside an isolated browser worker, with live terminal input,
not on the hosting server. Server execution, GDB, native run history, and native
remote collaboration are not exposed in this deployment.

Deploy the native templates, scripts, CSS, `vendor/xterm`, and `vendor/clang-wasm`
together, then restart/redeploy. The first browser compilation downloads about
29 MB of locally served toolchain files; later loads can use browser caching.
HTTPS plus COOP/COEP headers are required for live stdin. The WSGI wrapper and
Django page/worker responses set the required headers. Reverse proxies must
preserve them. Never copy the other project's .env or account database.

Backend validation: `python manage.py test compiler_portal.tests_native_browser`.
Browser validation: `node tests/native-inline-terminal.browser.cjs` and
`node tests/native-editor-controls.browser.cjs`. These checks render local fixture
pages; backend tests separately verify login, CSRF, and tab-session protection.

## Test and daily-task protection

Students must enter fullscreen before working on protected tests and daily tasks. Leaving fullscreen, switching tabs, or leaving the window pauses editing and records a server-persisted incident; overlapping browser events count once. Three incidents trigger submission. Assessment time continues while paused.

Teachers can change **Restrict paste** under Tests → Class mappings and Daily tasks → Tasks. It is enabled by default for existing and new assessments. Turning it off allows student paste and drag/drop; fullscreen, timing, and incident protection remain enabled. Daily-task settings apply to the questions in the same class/lab mapping.

Draft recovery is scoped to the student and attempt. Failed submission remains pending and retries after connectivity returns. At timeout or the incident limit, the server submits eligible progress saved before the cutoff; browser cache cannot override the deadline. Administrators can inspect read-only assessment guard records and audit events.

Apply database migrations before starting updated code. WSGI starts an expiry worker that checks every five seconds. For deployments without that worker, run `python manage.py finalize_assessments` from a scheduled process. Hosted copies require deployment of the updated source and assets. Browser monitoring deters and records violations; it cannot provide tamperproof device lockdown.

## Python browser compiler

The compiler chooser includes Python at `/portal/compiler/PYTHON/`. The locally bundled Pyodide 0.27.7 runtime runs standard-library Python in a dedicated browser worker. `input()` accepts text in the same terminal. Stop or Ctrl+C terminates the worker; runs stop after five minutes and output is limited to 200 KB. Source drafts are saved per user on the device; files can be opened or downloaded as `main.py`. Edit and View menus share the existing clipboard and font controls. HTTPS and cross-origin isolation are required for interactive input. No host Python execution endpoint or third-party package installation is exposed.


### Student compiler selection and Python deployment

Student login now opens `/online-compiler/`, with Oracle, C, C++ and Python cards. `/portal/student/` also opens this selector. Oracle SQL/PLSQL and its tool pages show one **All compilers** link instead of C/C++/Python shortcuts. Teacher and administrator login destinations remain unchanged.

The bundled `online-oracle-compiler/vendor/pyodide/python_stdlib.zip` is required at runtime and must be included in the source deployment. Its explicit `.gitignore` exception overrides the general ZIP ignore rule. Render builds run `python verify_python_runtime.py` before installing dependencies; missing or changed pinned runtime files fail the build instead of publishing a broken Python compiler. Worker startup errors are shown in the terminal, and versioned worker URLs retain cross-origin isolation headers.

Validation: `compiler_portal.tests_compiler_selection`, the existing login/workspace boundary tests and `workbench.tests_python_compiler`. `tests/python-runtime.browser.cjs` runs real Python print/input/multiple-input/EOF/Stop/error checks and verifies selection/Oracle navigation and both themes. Set PLAYWRIGHT_MODULE and CHROME_PATH for your browser tooling, and COMPILER_PREVIEW_DIR to the directory containing rendered `python.html`, `selection.html` and `oracle.html` fixtures.


### Account menu and reliable logout

The compiler chooser, C/C++, Python and signed-in account pages use `compiler_account_menu.html`, with an avatar/initial, All compilers, Change password and Sign out. Existing Oracle/tool-page profile/photo options remain available. Menus use shared theme tokens, dismiss on outside click or Escape, and expose keyboard labels.

All Sign out actions submit a CSRF-protected POST to `/accounts/logout/`; they do not require JavaScript to log out. The Oracle profile button keeps its existing ID for keyboard/terminal integrations, while the legacy scripted logout handler allows the form to submit normally. `compiler_portal.tests_account_menu` verifies visible account/logout controls and actual session termination from eight student page types, plus rejection of GET and missing-CSRF logout requests.
