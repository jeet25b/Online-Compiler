import os
from pathlib import Path
import dj_database_url
from django.core.exceptions import ImproperlyConfigured

def portal_database(base_dir, production=False, environ=None):
    env = os.environ if environ is None else environ
    url = env.get('DATABASE_URL', '').strip()
    if not url:
        if production:
            raise ImproperlyConfigured('Production requires DATABASE_URL for durable PostgreSQL portal storage.')
        return {'ENGINE':'django.db.backends.sqlite3', 'NAME': Path(base_dir) / 'portal.sqlite3'}
    if not url.startswith(('postgres://', 'postgresql://')):
        raise ImproperlyConfigured('DATABASE_URL must be a PostgreSQL URL.')
    try:
        config = dj_database_url.parse(url, conn_max_age=0, conn_health_checks=True)
    except Exception:
        raise ImproperlyConfigured('DATABASE_URL is invalid. Check the private hosting setting.') from None
    options = config.setdefault('OPTIONS', {})
    mode = options.setdefault('sslmode', 'require')
    options.setdefault('connect_timeout', 15)
    if production and mode not in {'require','verify-ca','verify-full'}:
        raise ImproperlyConfigured('Production PostgreSQL connections must require TLS.')
    if not all(config.get(key) for key in ('HOST','NAME','USER','PASSWORD')):
        raise ImproperlyConfigured('DATABASE_URL must include host, database, user and password.')
    config['DISABLE_SERVER_SIDE_CURSORS'] = True
    return config
