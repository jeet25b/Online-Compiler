import os
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'oraplay.compiler_settings')
from oraplay.wsgi import application
from waitress import serve
# Exactly one process owns live Oracle sessions. Threads share those sessions.
from compiler_portal.server import server_options
serve(application, **server_options())
