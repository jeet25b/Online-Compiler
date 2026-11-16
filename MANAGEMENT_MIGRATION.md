# Teacher and administrator module restoration

Restored legacy dashboard templates, public asset declarations, and management/classroom URL routes from New project. Existing backend models and business logic were retained; existing standalone compiler, OTP signup, saved connections and role login routes retain their precedence.

Teacher sign-in: /accounts/teacher/login/ -> /portal/teacher/.
Administrator sign-in: /accounts/admin/login/ -> /admin/.
Administration user management: /admin/workbench/portaluser/.

Student accounts cannot access teacher or admin management. Teachers use the legacy assignment/class scope checks. Teacher sessions select the TEACHER workspace after login, including users with additional teacher roles. Django administration retains its staff permissions. The compiler profile menu links to the appropriate management workspace.

This restores modules only. No classes, attendance, tests, announcements, shared code or assignments were copied from the source database. The previously migrated accounts and credentials remain intact. Classroom pages will be empty until their records are created or separately migrated. The compiler History API remains connected-schema history as requested earlier; cross-student portal history is not substituted into that API.

Apply existing additive migrations at deployment. No new schema migration is introduced by module restoration. Browser/email/Oracle end-to-end checks still need a deployed environment. Existing tests expecting /admin and classroom routes to be absent describe the old standalone boundary and must be updated to the restored role permissions.
