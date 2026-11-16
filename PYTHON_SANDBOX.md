# Python project sandbox on Render

The default PROJECT_EXECUTION_BACKEND=python runs uploaded SQL/TXT files through
python-oracledb Thin mode. SQL*Plus, Oracle Instant Client, and a custom Docker
image are not required. The existing oracledb requirement installs the driver.

## Database setup

Render hosts the web application; an external Oracle database executes SQL.
An ordinary FreeSQL practice account cannot provision isolated schemas.

1. Use an Oracle sandbox PDB reachable from Render.
2. Have its DBA review and install workbench/project_schema_broker.sql in that
   PDB using a trusted database administration tool. Replace __PROJECT_OWNER__
   with the intended restricted provisioning account. Do not run this installation
   through the learner compiler. The application never requires SYS/SYSTEM.
3. Set ORACLE_ALLOWED_HOSTS to include the exact database hostname.
4. Deploy with PROJECT_EXECUTION_BACKEND=python (already in render.yaml).
5. As a superuser, open File checker > Sandbox settings and save the provisioning
   account and DSN. Keep the existing encryption and Django security keys.
6. Upload examples/python-sandbox-project.sql and start a check. Confirm the
   trigger changes the row, the cursor block prints it, SELECT displays the
   result, and the per-file schema is removed on completion.

The broker installation remains a DBA task, but neither the Render runtime nor
file-check execution needs SQL*Plus. Existing encrypted connection profiles,
saved reports, progress records, limits, and API routes remain in use.

## Supported execution

SQL DDL/DML/queries; anonymous BEGIN/DECLARE blocks (including cursors); triggers;
procedures, functions, packages and types; COMMIT/ROLLBACK; DBMS_OUTPUT; input and
output NUMBER/VARCHAR2 binds; implicit query results. Put / on its own line after
each PL/SQL unit. Invalid compiled objects pause the check with USER_ERRORS
line/column diagnostics even when Oracle returns a compilation warning.

Supported client commands: PROMPT, DEFINE/UNDEFINE, VARIABLE (NUMBER,
VARCHAR2, CHAR), PRINT, EXEC/EXECUTE, DESC/DESCRIBE (table columns), SHOW USER,
LIST, CLEAR SQL/BUFFER, RUN or /, EXIT/QUIT. SET DEFINE, SERVEROUTPUT and AUTOCOMMIT
control the Python session. SET ECHO/VERIFY/FEEDBACK/HEADING/PAGESIZE/LINESIZE/
TIMING/SQLBLANKLINES are accepted with a message that the web report controls
formatting. Results are limited to 500 rows and bounded text output.

Native formatting commands, SPOOL, file includes, OS commands, and other
unimplemented SQL*Plus commands fail explicitly. Connection changes and database
administration remain blocked by the existing policy. This is not a complete
SQL*Plus interpreter.

## Session lifetime and failure handling

Each active check owns one connection; it is not returned to a pool between
statements. SQL*Plus-compatible autocommit defaults to ON. SET AUTOCOMMIT OFF
preserves transactions while this session remains alive. Variables and the SQL
buffer survive pause/correction in that process. Missing values prompt in the
existing UI; successful statements are not replayed when correcting a failure.

The current Render start.py runs a single Waitress process. Keep checks owned by
one process. Multiple workers/replicas need a dedicated execution owner and
routing; database progress alone does not preserve a live Oracle session.

Render sleep/redeploys/restarts end connections and roll back uncommitted work.
Saved reports survive in PostgreSQL. An interrupted file check with completed
statements requires a new check; it does not silently reconnect and replay SQL.
This also avoids claiming recovery of transaction/package/bind state that no
longer exists. Checks that returned no saved result can have an uncertain final
database outcome: inspect the report/database before retrying.

Expired schemas retain their existing cleanup mechanism. Run
python manage.py cleanup_project_schemas as an operational cleanup after
interruptions when needed. No periodic job is created by this change.

For a legacy host, PROJECT_EXECUTION_BACKEND=sqlplus selects the original backend
and PROJECT_SQLPLUS_EXECUTABLE can point to its executable.

## Validation

python manage.py test workbench.tests_project_python

Additional existing checker permission regressions are in
compiler_portal.tests_accounts_tools.ToolPermissionTests.

Tests mock Oracle calls and use an isolated portal test database. They cover mixed
SQL/trigger/cursor parsing, execution, bounded query results, output, compilation
errors, variables, correction/resume, transaction controls, command restrictions,
session cleanup, and missing-session behavior. Real broker provisioning and
Oracle execution must also be verified against the approved sandbox PDB.
