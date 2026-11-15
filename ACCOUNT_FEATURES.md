# Portal accounts, credentials and compiler tools

## What is included

- Create account: choose a portal username, email, and password. Registration creates an inactive non-administrator account and emails a verification link. The user confirms the link before login is enabled. Links expire after 24 hours.
- Forgot password: enter the account email and receive a single-use password-reset link valid for one hour. The response does not reveal whether the email matches an active account.
- Password visibility: keyboard-accessible eye buttons on login, registration, password change, and password reset forms. Existing separate database-connection controls are retained.
- Portal usernames, emails, Argon2 password hashes, and account-verification records use the portal PostgreSQL database in production. Passwords are never stored in recoverable plaintext.
- Saved database usernames/connect strings and encrypted database passwords use OracleConnectionProfile and PortalUser records in the same PostgreSQL database. They remain separate from portal login credentials. Saving remains opt-in in the database connection dialog; unchecked means the database password is not persisted.
- Shared Code: every authenticated portal user can read published examples. Only superusers can publish and unpublish them. Content is escaped when displayed. Shared records and publication state are stored in PostgreSQL.
- File checker: restores the original per-file isolated Oracle schema checker, sequential execution, error correction/resume, and saved reports. It is not a replacement that runs an uploaded file directly in the user's practice schema.

## Enable account email on Render

Email is sent through an HTTPS API because free Render services restrict SMTP ports. No email is actually sent by local regression tests.

Choose ONE provider:

### Brevo (suitable if you do not already have a custom sender domain)

1. Open https://www.brevo.com/ and create an account on its free offering if available for your account.
2. Add a sender email that you own and complete its verification. Ensure transactional email sending is activated on the account.
3. Create an API key, not an SMTP password.
4. In Render > Environment, add BREVO_API_KEY with that private API key and DEFAULT_FROM_EMAIL with the exact verified sender address (optionally `Online Compiler <verified-address>`).
5. Keep the existing Neon URL, DJANGO_SECRET_KEY, and DB_CREDENTIALS_ENCRYPTION_KEY unchanged. Save/redeploy.
6. Test registration and password recovery with a real inbox, including the spam folder. Provider approval and usage limits apply. Brevo may rewrite a free/unauthenticated sender address for deliverability.

References: https://developers.brevo.com/docs/send-a-transactional-email and https://help.brevo.com/hc/en-us/articles/14925263522578-Comply-with-Gmail-Yahoo-and-Microsoft-s-requirements-for-email-senders

### Resend (alternative)

Configure a verified sender/domain with Resend and add RESEND_API_KEY and DEFAULT_FROM_EMAIL to Render. Do not use a test-only sender for public registration. If both API keys exist, Brevo takes priority. See https://resend.com/docs/api-reference/emails/send-email.

The application will display a configuration message instead of registering an unusable account if email credentials are missing. A failed registration email rolls back the new account. Email budgets are persisted in PostgreSQL, with per-address and overall limits; account routes also have a basic process-local request limiter. Provider-side abuse controls and quotas still apply.

No email-provider account was created or connected by this code change. Never paste API keys, recovery links or database passwords into screenshots or GitHub.

## Publish shared code

Sign in with your portal superuser account, open Shared code, expand Publish code for all users, enter a title/editor type/code, and publish. All portal accounts can then read/copy the example. Unpublish removes it from normal user access without deleting the stored record. Staff-only or learner accounts cannot publish.

## Enable the original isolated File checker

The UI and original checking backend are restored, but execution requires external prerequisites that ordinary FreeSQL practice access does not satisfy:

1. Install the Oracle SQL*Plus native client and required libraries on the execution server. The current Render Python runtime does not include SQL*Plus automatically. Set PROJECT_SQLPLUS_EXECUTABLE to its absolute executable path. A custom Docker image or separately managed execution host may be needed.
2. Use an approved Oracle PDB/database where its DBA can install workbench/project_schema_broker.sql. The broker creates/removes restricted PCHK_ schemas through narrowly scoped definer-rights procedures. Install it only in the intended sandbox PDB; review it with the DBA.
3. The application uses a restricted provisioning account granted execution on PCHK_BROKER.SCHEMAS; never enter SYS/SYSTEM credentials in the compiler. Add the actual sandbox hostname to ORACLE_ALLOWED_HOSTS.
4. Sign in as a superuser, open File checker > Sandbox settings, and configure this account. Its saved password is encrypted in PostgreSQL.
5. Validate schema creation, statement-by-statement execution, errors/corrections, reports, and schema removal with a disposable test file.

FreeSQL can continue to be used in the normal editor. If its provider does not allow the broker/schema-provisioning privileges, use the approved local Oracle server over private networking for isolated checks. A cloud website cannot reach a visitor's localhost directly.

New sandbox configuration starts with two concurrent slots total to suit small hosts; COMPILER_CHECKER_CAPACITY controls the maximum accepted through this standalone UI. The host still needs enough RAM/CPU for native Oracle clients. Free Render sleep/restarts end live native processes; reports persist but in-flight execution does not survive a restart. Use the existing cleanup_project_schemas management command on the configured host after interruptions to clean up expired schemas. No cleanup automation was scheduled by this change.

## Deployment and verification

Commit/push the code, wait for GitHub checks, and let Render redeploy. start.py applies the additive account-email/rate-budget migration; existing accounts and saved connection records are not rewritten or deleted. Keep both security keys unchanged. Only the standalone D:\Online Compiler project was modified.

Test public signup/email activation, portal login, eye buttons, password recovery and token reuse, database-password decryption after a portal-password reset, ordinary-user publishing denial, code escaping, report ownership, both themes and mobile layout. Local tests exercise auth/permissions/backup behavior with isolated databases and mocked email. Real email delivery, hosted PostgreSQL, visual browser behavior and isolated Oracle execution still require end-to-end checks with the configured services.

## Gmail OTP alternative

For Gmail delivery on Render, use the HTTPS Gmail API and OAuth refresh token. See [GMAIL_OTP_SETUP.md](GMAIL_OTP_SETUP.md) for sender authorization, environment variables, migration and verification steps. Gmail mode uses a mandatory, expiring email OTP for registration; password recovery links use the same Gmail delivery backend.

## Account IDs and sign-in identifiers

Every existing and new user has a stable account ID derived from their immutable database ID, formatted OC-00000042. No usernames or passwords are rewritten. New registration and verification emails show this ID and the username; passwords are never emailed. Mobile number is optional, normalized to digits, and must include the country code as entered at registration. The new AccountEmail mobile reservation is unique when provided; blank values are stored as NULL so many users can omit it. Migration 0004 copies only unambiguous existing mobile values.

The standalone compiler backend accepts account ID, case-insensitive email or username, or formatted mobile plus the existing portal password. Inactive/unverified registrations cannot sign in. If legacy contact details or identifiers match multiple accounts, contact-based login is rejected; use the unique account ID instead. This does not mark a mobile number as verified. Username prefixes OC- are reserved for account IDs.

Deploy with the existing migration startup command. Existing API sessions retain their prior authentication backend until their next login; password changes continue to invalidate Django sessions normally.
