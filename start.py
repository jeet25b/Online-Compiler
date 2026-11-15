"""Apply migrations at startup (free Render has no separate pre-deploy step)."""
import os
os.environ.setdefault('DJANGO_SETTINGS_MODULE','oraplay.compiler_settings')
from django.core.management import call_command
import django
django.setup()
call_command('migrate', interactive=False, verbosity=1)
from oraplay.wsgi import application
from waitress import serve
serve(application,host='0.0.0.0',port=int(os.environ.get('PORT','8000')),threads=8)
