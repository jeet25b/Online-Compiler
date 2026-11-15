import os
import oracledb

def validate_destination(dsn):
    params = oracledb.ConnectParams()
    params.parse_connect_string(dsn)
    hosts = params.host if isinstance(params.host, list) else [params.host]
    allowed = {v.strip().lower() for v in os.environ.get('ORACLE_ALLOWED_HOSTS', '').split(',') if v.strip()}
    if not hosts or any(not host or host.lower() not in allowed for host in hosts):
        raise ValueError('Database host is not approved. Ask the administrator to configure the FreeSQL or private-network host.')
