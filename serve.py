import os
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'oraplay.compiler_settings')
from oraplay.wsgi import application
from waitress import serve
# Exactly one process owns live Oracle sessions. Threads share those sessions.
serve(application, host='0.0.0.0', port=int(os.environ.get('PORT', '8000')), threads=8)
