# Validation

Run `python manage.py check`, `python manage.py test compiler_portal`, and production `python manage.py check --deploy` using real hosting settings. GitHub CI runs the first two checks.

Before public release, verify real FreeSQL and local/VPN connections, SQL and PL/SQL output, schema privilege compatibility, commit/rollback, disconnect/reconnect, saved credentials, history ownership, both themes, password changes, expired sessions, backups and restore. Browser rendering and real Oracle execution require separate end-to-end verification. No production-readiness claim is made by copying the project.

## Completed local checks

Django system check passed. Seven focused tests passed: route exclusion, API authentication, login/workspace rendering, asset delivery and login CSRF, POST-only logout, saved-password encryption round trip, and approved database destination enforcement. All inherited migrations applied successfully to a fresh local metadata database. Static file collection passed. Live FreeSQL/local Oracle execution and visual browser checks remain pending.

Tab authentication update: successful portal login binds a tab-held key to the server session. New tabs require login; refresh in the signed-in tab continues. Cookie-only compiler requests and independent compiler-cookie access are rejected. Server restart is required to load middleware changes. Restored/duplicated tabs can retain browser sessionStorage; strict detection of every browser close is not guaranteed. No reliance is placed on unreliable unload requests.

Validation: standalone project 15 tests passed; original project 8 tests passed against an isolated in-memory test database. Embedded bootstrap JavaScript passed Node syntax checking. Visual browser close/reopen testing remains pending.

## Render/Neon durable storage update

Production requires PostgreSQL DATABASE_URL and TLS; it cannot silently use SQLite. Portal metadata and server-saved SQL/media use the database. Encrypted backup/restore regression checks passed locally, including recovered portal password verification and Oracle saved-password decryption. The local suite now has 22 passing tests. Both new migrations applied locally; no pending model migrations. GitHub Actions now includes a PostgreSQL 17 service; that remote job and real Neon/Render end-to-end verification still need to run after pushing. Cloud signup, credentials, data transfer and publishing remain outstanding.

## Account and tool restoration

41 local regression tests passed after adding verified registration, resend verification, single-use password recovery, HTTPS mail transports, credential preservation across portal resets, admin-only publishing, safe code rendering, private checker reports, and tab checks for new routes. New templates compile and inline JavaScript passed Node syntax validation. No pending model migrations were detected. No cloud database, email provider or isolated Oracle sandbox was contacted by these tests. Real email delivery, PostgreSQL CI, native SQL*Plus/broker execution, and browser layout verification remain pending. AccountEmail and EmailBudget use additive migrations; saved credentials are not re-encrypted or removed by this change.
