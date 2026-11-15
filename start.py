"""Apply migrations at startup (free Render has no separate pre-deploy step)."""
import os
os.environ.setdefault('DJANGO_SETTINGS_MODULE','oraplay.compiler_settings')
from django.core.management import call_command
import django
django.setup()
call_command('migrate', interactive=False, verbosity=1)
from oraplay.wsgi import application
from waitress import serve
from compiler_portal.server import server_options
serve(application, **server_options())
