"""Stateful project checks using python-oracledb Thin mode, without SQL*Plus."""
import decimal
import re
import threading
import time

import oracledb

from .project_sqlplus import (
    CLIENT_COMMAND, COMMAND_NAMES, SQLPlusError, SQLPlusInputRequired,
    command_text, validate_project_command,
)
from .sql_lexer import is_plsql_statement, ordered_bind_names, prepare_statement, split_statements, tokens


class PythonProjectSession:
    def __init__(self):
        self.lock = threading.Lock()
        self.last_used = time.monotonic()
        self.next_index = 0
        self.secret = ''
        self.connection = None
        self.substitution_inputs = {}
        self.pending_inputs = []
        self.binds = {}
        self.define = '&'
        self.serveroutput = True
        self.buffer = ''
        self.last_statement = None
        self.last_table = None

    def is_alive(self):
        return self.connection is not None and self.connection.is_healthy()

    def connect(self, username, password, dsn):
        from .views import connect_info, connect_options, open_oracle_connection
        if not oracledb.is_thin_mode():
            raise SQLPlusError('The Python sandbox requires python-oracledb Thin mode.')
        self.secret = password
        self.schema_username = username
        self.connection = open_oracle_connection(connect_options({
            'user': username, 'password': password, 'connectString': dsn,
        }))
        try:
            connect_info(self.connection, dsn, username)
            # Match the existing file checker default, not the worksheet setting.
            self.connection.autocommit = True
            with self.connection.cursor() as cursor:
                cursor.callproc('DBMS_OUTPUT.ENABLE', [200000])
        except Exception:
            self.close()
            raise

    def close(self):
        connection, self.connection = self.connection, None
        self.binds.clear()
        self.secret = ''
        if connection is not None:
            connection.close()

    def provide_inputs(self, values):
        if not isinstance(values, list) or len(values) > 128:
            raise SQLPlusError('Invalid variable input list.')
        allowed = {(item['kind'], item['name']) for item in self.pending_inputs}
        for item in values:
            if not isinstance(item, dict):
                raise SQLPlusError('Invalid variable value.')
            kind, name = item.get('kind'), str(item.get('name', '')).upper()
            value = str(item.get('value', ''))
            if (kind, name) not in allowed or not re.fullmatch(r'[A-Za-z0-9_$#]+', name):
                raise SQLPlusError('Only requested variables can be supplied.')
            if len(value) > 1000 or '\x00' in value:
                raise SQLPlusError('Variable values must be at most 1,000 characters without NUL.')
            if kind == 'substitution':
                if '\r' in value or '\n' in value:
                    raise SQLPlusError('Substitution values must be a single line.')
                self.substitution_inputs[name] = value
            elif kind == 'bind':
                datatype = item.get('datatype', 'VARCHAR2').upper()
                if datatype not in {'NUMBER', 'VARCHAR2'}:
                    raise SQLPlusError('Unsupported bind variable type.')
                try:
                    parsed = decimal.Decimal(value) if datatype == 'NUMBER' and value else value or None
                    if isinstance(parsed, decimal.Decimal) and not parsed.is_finite():
                        raise ValueError
                except decimal.InvalidOperation as exc:
                    raise SQLPlusError(f'{name} requires a number.') from exc
                except ValueError as exc:
                    raise SQLPlusError(f'{name} requires a number.') from exc
                self._declare(name, datatype, parsed)

    def _declare(self, name, datatype, value=None, size=4000):
        with self.connection.cursor() as cursor:
            variable = cursor.var(oracledb.DB_TYPE_NUMBER if datatype == 'NUMBER' else str, size=size)
            if value is not None:
                variable.setvalue(0, value)
            self.binds[name.upper()] = variable

    def _expand(self, text):
        if not self.define:
            return text, []
        missing = []
        def replace(match):
            name = match[1].upper()
            if name not in self.substitution_inputs:
                if name not in missing:
                    missing.append(name)
                return match[0]
            return self.substitution_inputs[name]
        expanded = re.sub(re.escape(self.define) + r'{1,2}([A-Za-z0-9_$#]+)\.?', replace, text)
        return expanded, [{'kind': 'substitution', 'name': name} for name in missing]

    def _table(self, cursor):
        columns = [item[0] for item in cursor.description]
        rows = cursor.fetchmany(501)
        # Bounded, JSON-safe snapshots; do not retain live LOB handles in reports.
        size = 0
        converted = []
        for row in rows[:500]:
            cells = []
            for value in row:
                if isinstance(value, oracledb.LOB):
                    value = value.read(1, 4001)
                cell = '' if value is None else str(value)
                if len(cell) > 4000:
                    cell = cell[:4000] + '…'
                size += len(cell)
                if size > 200000:
                    raise SQLPlusError('Query output exceeded 200,000 characters. Limit the result size.')
                cells.append(cell)
            converted.append(cells)
        table = {'columns': columns, 'rows': converted, 'rowCount': len(converted), 'truncated': len(rows) > 500}
        self.last_table = table
        lines = [' | '.join(columns), *(' | '.join(row) for row in converted)]
        if table['truncated']:
            lines.append('Results limited to 500 rows.')
        return '\n'.join(lines)

    def _output(self, cursor):
        line, status = cursor.var(str, size=32767), cursor.var(int)
        output, size = [], 0
        while True:
            cursor.callproc('DBMS_OUTPUT.GET_LINE', [line, status])
            if status.getvalue() != 0:
                break
            value = line.getvalue() or ''
            size += len(value) + 1
            if size > 200000:
                cursor.callproc('DBMS_OUTPUT.DISABLE')
                cursor.callproc('DBMS_OUTPUT.ENABLE', [200000])
                raise SQLPlusError('DBMS_OUTPUT exceeded 200,000 characters.')
            if self.serveroutput:
                output.append(value)
        return '\n'.join(output)

    def _compilation_errors(self, cursor, sql):
        # Inspect only the object just compiled, never unrelated invalid objects.
        parts = [t for t in tokens(sql) if t['kind'] != 'comment']
        header = ' '.join(t['text'] for t in parts)
        identifier = r'(?:"(?:[^"]|"")+"|[A-Za-z][A-Za-z0-9_$#]*)'
        match = re.match(
            r'^CREATE\s+(?:OR\s+REPLACE\s+)?(?:(?:NON)?EDITIONABLE\s+)?'
            r'(PROCEDURE|FUNCTION|PACKAGE(?:\s+BODY)?|TRIGGER|TYPE(?:\s+BODY)?)\s+'
            r'(' + identifier + r')(?:\s*\.\s*(' + identifier + r'))?', header, re.I)
        if not match:
            return
        def name(value):
            return value[1:-1].replace('""', '"') if value.startswith('"') else value.upper()
        object_name = name(match[3] or match[2])
        if match[3] and name(match[2]) != self.schema_username.strip('"').upper():
            return
        cursor.execute("SELECT line, position, text FROM user_errors WHERE name = :name AND type = :type AND attribute = 'ERROR' ORDER BY sequence",
                       {'name': object_name, 'type': ' '.join(match[1].upper().split())})
        errors = cursor.fetchmany(501)
        if errors:
            raise SQLPlusError('\n'.join(f'Line {line}, column {position}: {text}' for line, position, text in errors[:500]))

    def _client_command(self, text):
        # SET TRANSACTION/ROLE/CONSTRAINTS are Oracle SQL, not client settings.
        if re.match(r'^SET\s+(?:TRANSACTION|ROLE|CONSTRAINTS)\b', text, re.I):
            return None
        if not CLIENT_COMMAND.match(text):
            return None
        fields = text.split(None, 1)
        first, argument = fields[0], fields[1] if len(fields) > 1 else ''
        first = first.upper()
        command = next((name for name, minimum in COMMAND_NAMES
                        if len(first) >= minimum and name.startswith(first)), first)
        argument = argument.strip().removesuffix(';').rstrip()
        if command == 'PROMPT':
            return argument, False
        if command in {'EXIT', 'QUIT'}:
            if argument.upper() not in {'', 'SUCCESS', 'COMMIT', 'ROLLBACK'}:
                raise SQLPlusError('Use EXIT, EXIT COMMIT, or EXIT ROLLBACK.')
            if argument.upper() == 'ROLLBACK':
                self.connection.rollback()
            else:
                self.connection.commit()
            return 'Project script requested exit.', True
        if command == 'SET':
            setting, _, value = argument.partition(' ')
            setting, value = setting.upper(), value.strip().upper()
            if setting in {'DEFINE', 'DEF'}:
                if value == 'OFF':
                    self.define = ''
                elif value == 'ON':
                    self.define = '&'
                elif len(value) == 1 and not value.isspace():
                    self.define = value
                else:
                    raise SQLPlusError('Use SET DEFINE ON, OFF, or one character.')
            elif setting == 'SERVEROUTPUT' and re.fullmatch(r'(?:ON|OFF)(?:\s+SIZE\s+(?:UNLIMITED|\d+))?(?:\s+FORMAT\s+(?:WRAPPED|WORD_WRAPPED|TRUNCATED))?', value):
                self.serveroutput = value.startswith('ON')
            elif setting == 'AUTOCOMMIT' and value in {'ON', 'OFF'}:
                if value == 'ON' and not self.connection.autocommit:
                    self.connection.commit()
                self.connection.autocommit = value == 'ON'
            elif setting in {'ECHO', 'VERIFY', 'FEEDBACK', 'HEADING', 'PAGESIZE', 'LINESIZE', 'TIMING', 'SQLBLANKLINES'}:
                return f'SET {setting}: output uses the web report format.', False
            else:
                raise SQLPlusError(f'SET {setting} is not supported by the Python checker.')
            return '', False
        if command == 'DEFINE':
            match = re.fullmatch(r'([A-Za-z0-9_$#]+)\s*=\s*(.*)', argument)
            if match:
                value = match[2]
                if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
                    value = value[1:-1]
                self.substitution_inputs[match[1].upper()] = value
                return '', False
            names = [argument.upper()] if argument else sorted(self.substitution_inputs)
            return '\n'.join(f'{name} = {self.substitution_inputs[name]}' for name in names if name in self.substitution_inputs), False
        if command == 'UNDEFINE':
            for name in argument.split():
                self.substitution_inputs.pop(name.upper(), None)
            return '', False
        if command == 'VARIABLE':
            if not argument:
                return '\n'.join(self.binds), False
            match = re.fullmatch(r'([A-Za-z][A-Za-z0-9_$#]*)\s+(NUMBER|VARCHAR2|CHAR)(?:\((\d+)\))?', argument, re.I)
            if not match or int(match[3] or 4000) > 32767:
                raise SQLPlusError('Use VARIABLE name NUMBER or VARIABLE name VARCHAR2(size), at most 32767.')
            self._declare(match[1], match[2].upper(), size=int(match[3] or 4000))
            return '', False
        if command == 'PRINT':
            names = argument.upper().split() if argument else list(self.binds)
            if any(name not in self.binds for name in names):
                raise SQLPlusError('PRINT requires a declared bind variable.')
            return '\n'.join(f'{name} = {self.binds[name].getvalue()}' for name in names), False
        if command == 'SHOW' and argument.upper() == 'USER':
            return f'USER is "{self.schema_username}"', False
        if command == 'DESCRIBE':
            identifier = r'(?:"(?:[^"]|"")+"|[A-Za-z][A-Za-z0-9_$#]*)'
            match = re.fullmatch(r'(' + identifier + r')(?:\.(' + identifier + r'))?', argument)
            if not match:
                raise SQLPlusError('Use DESC table or DESC schema.table.')
            def name(value):
                return value[1:-1].replace('""', '"') if value.startswith('"') else value.upper()
            owner = name(match[1]) if match[2] else self.schema_username.strip('"').upper()
            table = name(match[2] or match[1])
            with self.connection.cursor() as cursor:
                cursor.execute('SELECT column_name AS "Name", nullable AS "Nullable", data_type AS "Type" FROM all_tab_columns WHERE owner = :owner AND table_name = :name ORDER BY column_id',
                               {'owner': owner, 'name': table})
                output = self._table(cursor)
                if not self.last_table['rows']:
                    raise SQLPlusError(f'Object {argument} does not exist or is not accessible.')
                return output, False
        if command == 'CLEAR' and argument.upper() in {'SQL', 'BUFFER'}:
            self.buffer = ''
            return '', False
        if command == 'LIST':
            return self.buffer, False
        raise SQLPlusError(f'{first} is not supported by the Python checker. Use SQL/PLSQL and supported web checker commands.')

    def execute(self, statement):
        self.last_used = time.monotonic()
        self.last_statement = None
        self.last_table = None
        text = command_text(statement)
        validate_project_command(text)
        if re.fullmatch(r'(?:R(?:U(?:N)?)?|/)\s*;?', text, re.I):
            if not self.buffer:
                raise SQLPlusError('Nothing in SQL buffer to run.')
            text = self.buffer
        expanded, missing = self._expand(text)
        validate_project_command(expanded)
        if expanded != text and len(split_statements(expanded, sqlplus=True, client_command=CLIENT_COMMAND)) != 1:
            raise SQLPlusError('Substitution values cannot add extra statements.')
        is_exec = bool(re.match(r'^EXEC(?:UTE)?\s+', expanded, re.I))
        if is_exec:
            expanded = 'BEGIN ' + re.sub(r'^EXEC(?:UTE)?\s+', '', expanded, flags=re.I).rstrip().removesuffix(';') + '; END;'
        if not CLIENT_COMMAND.match(expanded) or is_exec:
            missing += [{'kind': 'bind', 'name': name} for name in ordered_bind_names(expanded) if name.upper() not in self.binds]
        if missing:
            self.pending_inputs = missing
            raise SQLPlusInputRequired(missing)
        self.last_statement = expanded
        result = self._client_command(expanded)
        if result is not None:
            self.pending_inputs = []
            return result
        parts = [part for part in tokens(expanded) if part['kind'] != 'comment']
        if parts and parts[-1]['text'] == '/' and is_plsql_statement(expanded):
            expanded = expanded[:parts[-1]['start']].rstrip()
        elif parts and parts[-1]['text'] == ';' and not is_plsql_statement(expanded):
            expanded = expanded[:parts[-1]['start']]
        sql = prepare_statement(expanded)
        if not sql:
            raise SQLPlusError('No executable statement.')
        self.buffer = expanded
        parameters = {name: self.binds[name.upper()] for name in ordered_bind_names(sql)}
        try:
            with self.connection.cursor() as cursor:
                cursor.execute(sql, parameters)
                output = self._table(cursor) if cursor.description else ''
                if not cursor.description and re.match(r'^(?:INSERT|UPDATE|DELETE|MERGE)\b', sql, re.I):
                    output = f'{cursor.rowcount} row(s) affected.'
                try:
                    implicit_results = cursor.getimplicitresults() if is_plsql_statement(sql) else []
                except Exception as exc:
                    if not str(exc).startswith('DPY-1004:'):
                        raise
                    implicit_results = []
                for implicit in implicit_results:
                    try:
                        table_output = self._table(implicit)
                        output = '\n'.join(filter(None, [output, table_output]))
                    finally:
                        implicit.close()
                self._compilation_errors(cursor, sql)
                dbms_output = self._output(cursor)
                self.pending_inputs = []
                return '\n'.join(filter(None, [output, dbms_output])), False
        except Exception as exc:
            message = str(exc)
            if self.secret:
                message = message.replace(self.secret, '[redacted]')
            # Discard output from the failed statement so it cannot leak into the next.
            try:
                with self.connection.cursor() as cursor:
                    output = self._output(cursor)
                    if output:
                        message += '\n' + output
            except Exception:
                pass
            raise SQLPlusError(message) from exc
