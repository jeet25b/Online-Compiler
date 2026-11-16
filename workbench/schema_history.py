"""Successful portal SQL copied to the user's connected Oracle schema."""
import oracledb
from .password_privacy import redact_text

TABLE = 'PORTAL_SQL_HISTORY'
COLUMNS = {'HISTORY_ID', 'EXECUTED_AT', 'PORTAL_USER', 'EXECUTION_SOURCE', 'SQL_TEXT', 'DURATION_MS', 'ROW_COUNT'}
WARNING = 'SQL succeeded, but its schema history could not be saved to PORTAL_SQL_HISTORY.'
CREATE_SQL = """CREATE TABLE PORTAL_SQL_HISTORY (
    HISTORY_ID NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    EXECUTED_AT TIMESTAMP WITH TIME ZONE DEFAULT SYSTIMESTAMP NOT NULL,
    PORTAL_USER VARCHAR2(150 CHAR),
    EXECUTION_SOURCE VARCHAR2(20 CHAR) NOT NULL,
    SQL_TEXT CLOB NOT NULL,
    DURATION_MS NUMBER,
    ROW_COUNT NUMBER
)"""


def _code(error):
    return getattr(error.args[0], 'code', None) if error.args else None


def ensure_history_table(connection):
    """Called on a new login connection or a dedicated history connection only."""
    with connection.cursor() as cursor:
        cursor.execute('SELECT 1 FROM user_tables WHERE table_name = :name', name=TABLE)
        if cursor.fetchone() is None:
            try:
                cursor.execute(CREATE_SQL)
            except Exception as error:
                if _code(error) != 955:
                    raise
                # Another login may have created it. Never accept a name collision
                # with a view or another object, or replace an existing object.
                cursor.execute('SELECT 1 FROM user_tables WHERE table_name = :name', name=TABLE)
                if cursor.fetchone() is None:
                    raise
        cursor.execute('SELECT column_name FROM user_tab_columns WHERE table_name = :name', name=TABLE)
        if not COLUMNS.issubset({row[0] for row in cursor.fetchall()}):
            raise ValueError('PORTAL_SQL_HISTORY already exists with an incompatible structure.')


class SchemaHistoryRecorder:
    """Reuse a dedicated history connection, never the learner transaction."""
    def __init__(self, settings, username, source, opener):
        self.settings = settings
        self.username = username
        self.source = source
        self.opener = opener
        self.connection = None
        self.warning = ''
        self.unavailable = False

    def begin_request(self, username, source):
        self.username, self.source = username, source
        self.warning = ''
        if self.connection is not None:
            try:
                healthy = self.connection.is_healthy()
            except Exception:
                healthy = False
            if self.unavailable or not healthy:
                self.close()
        self.unavailable = False

    def record(self, sql, duration_ms, row_count):
        if self.unavailable:
            return
        try:
            if self.connection is None:
                if not all(self.settings.get(key) for key in ('user', 'password', 'connectString')):
                    raise ValueError('No schema credentials available.')
                self.connection = self.opener(self.settings)
                ensure_history_table(self.connection)
            with self.connection.cursor() as cursor:
                cursor.setinputsizes(sql_text=oracledb.DB_TYPE_CLOB)
                cursor.execute("""INSERT INTO PORTAL_SQL_HISTORY
                    (PORTAL_USER, EXECUTION_SOURCE, SQL_TEXT, DURATION_MS, ROW_COUNT)
                    VALUES (:portal_user, :source, :sql_text, :duration_ms, :row_count)""",
                    portal_user=str(self.username)[:150], source=self.source,
                    sql_text=redact_text(str(sql), bare_token=True),
                    duration_ms=max(0, duration_ms), row_count=max(0, row_count))
            self.connection.commit()
        except Exception:
            self.warning = WARNING
            self.unavailable = True
            if self.connection is not None:
                try:
                    self.connection.rollback()
                except Exception:
                    pass

    def close(self):
        if self.connection is not None:
            try:
                self.connection.close()
            except Exception:
                pass
            self.connection = None
