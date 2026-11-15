"""Waitress transport settings for Render's TLS-terminated ingress."""
import os

def server_options(environ=None):
    env = os.environ if environ is None else environ
    options = {'host':'0.0.0.0','port':int(env.get('PORT','8000')),'threads':8}
    # Render redirects public HTTP to HTTPS and terminates TLS at its edge.
    # Describe that fixed transport without trusting arbitrary forwarded headers.
    if env.get('RENDER') == 'true':
        options['url_scheme'] = 'https'
    return options
