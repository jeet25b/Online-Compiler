from .settings import *
from django.core.exceptions import ImproperlyConfigured

ROOT_URLCONF = 'oraplay.urls'
LOGIN_URL = '/accounts/login/'
LOGIN_REDIRECT_URL = '/online-compiler/'
LOGOUT_REDIRECT_URL = '/accounts/login/'
ALLOWED_HOSTS = [v.strip() for v in os.environ.get('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',') if v.strip()]
render_hostname = os.environ.get('RENDER_EXTERNAL_HOSTNAME', '').strip()
if render_hostname and render_hostname not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(render_hostname)
CSRF_TRUSTED_ORIGINS = [v.strip() for v in os.environ.get('CSRF_TRUSTED_ORIGINS', '').split(',') if v.strip()]
if render_hostname and f'https://{render_hostname}' not in CSRF_TRUSTED_ORIGINS:
    CSRF_TRUSTED_ORIGINS.append(f'https://{render_hostname}')
MIDDLEWARE = [
    'compiler_portal.performance.SlowRequestMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.locale.LocaleMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    "workbench.tab_auth.CompilerTabMiddleware",
    'compiler_portal.security.CompilerSecurityMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'workbench.password_privacy.PasswordPrivacyMiddleware',
]
if os.environ.get('RENDER') == 'true' and not WORKBENCH_PRODUCTION:
    raise ImproperlyConfigured('Render requires WORKBENCH_DEPLOYMENT=production; refusing temporary local portal storage.')

# This database stores portal metadata only. Learner SQL always uses Oracle.
DATA_DIR = Path(os.environ.get('COMPILER_DATA_DIR', str(BASE_DIR / 'runtime')))
DATA_DIR.mkdir(parents=True, exist_ok=True)
from compiler_portal.database import portal_database
DATABASES = {'default': portal_database(DATA_DIR, WORKBENCH_PRODUCTION)}
INSTALLED_APPS = [*INSTALLED_APPS, 'compiler_portal']
STORAGES = {
    'default': {'BACKEND': 'compiler_portal.storage.DatabaseStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
}
MEDIA_ROOT = DATA_DIR / 'media'
PASSWORD_HASHERS = ['django.contrib.auth.hashers.Argon2PasswordHasher', 'django.contrib.auth.hashers.PBKDF2PasswordHasher']
SESSION_COOKIE_NAME = 'compiler_session'
SESSION_COOKIE_AGE = 60 * 60
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_SAVE_EVERY_REQUEST = True
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = WORKBENCH_PRODUCTION
SECURE_SSL_REDIRECT = WORKBENCH_PRODUCTION
SECURE_HSTS_SECONDS = 0
if os.environ.get('TRUST_PROXY_HTTPS', 'false').lower() == 'true':
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
if WORKBENCH_PRODUCTION and len(DB_CREDENTIALS_ENCRYPTION_KEY) < 32:
    raise ImproperlyConfigured('Set a separate DB_CREDENTIALS_ENCRYPTION_KEY of at least 32 characters.')

if WORKBENCH_PRODUCTION and len(SECRET_KEY) < 50:
    raise ImproperlyConfigured('Use a random DJANGO_SECRET_KEY of at least 50 characters.')

COMPILER_TAB_LOGIN_URL = '/accounts/login/'

# HTTPS transactional mail for verified signup and single-use password recovery.
EMAIL_BACKEND = 'compiler_portal.email_backend.HttpsEmailBackend'
RESEND_API_KEY = os.environ.get('RESEND_API_KEY','')
DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL','')
PASSWORD_RESET_TIMEOUT = 3600

BREVO_API_KEY = os.environ.get('BREVO_API_KEY','')

# Gmail uses HTTPS OAuth on hosts that block SMTP, including Render Free.
ACCOUNT_EMAIL_PROVIDER = os.environ.get('ACCOUNT_EMAIL_PROVIDER', 'gmail_smtp').strip().lower()
GMAIL_CLIENT_ID = os.environ.get('GMAIL_CLIENT_ID', '').strip()
GMAIL_CLIENT_SECRET = os.environ.get('GMAIL_CLIENT_SECRET', '').strip()
GMAIL_REFRESH_TOKEN = os.environ.get('GMAIL_REFRESH_TOKEN', '').strip()
EMAIL_VERIFICATION_MODE = os.environ.get('EMAIL_VERIFICATION_MODE', 'otp' if ACCOUNT_EMAIL_PROVIDER in {'gmail', 'gmail_api', 'gmail_smtp'} else 'link')
if ACCOUNT_EMAIL_PROVIDER in {'gmail', 'gmail_api'}:
    EMAIL_BACKEND = 'compiler_portal.email_backend.GmailApiBackend'

GMAIL_LOGIN_EMAIL = os.environ.get('GMAIL_LOGIN_EMAIL', '').strip()
GMAIL_APP_PASSWORD = os.environ.get('GMAIL_APP_PASSWORD', '').replace(' ', '').strip()
if ACCOUNT_EMAIL_PROVIDER == 'gmail_smtp':
    EMAIL_BACKEND = 'compiler_portal.email_backend.GmailSmtpBackend'

AUTHENTICATION_BACKENDS = ['compiler_portal.authentication.IdentifierBackend']

# The History tab reads successful SQL from the connected Oracle schema.
COMPILER_HISTORY_STORAGE = 'connected-schema'

CSRF_FAILURE_VIEW = 'compiler_portal.csrf.failure'
