"""Render-only execution broker. Student code is never executed on this host.

Single-process registry matches this app's Waitress/Oracle-session deployment.
Every remote sandbox has a provider-enforced lifetime even if this process dies.
"""
import atexit
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import secrets
import tempfile
import threading
import time
from dataclasses import dataclass, field

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.views.decorators.http import require_GET, require_POST
from django.views.decorators.cache import never_cache

log = logging.getLogger(__name__)
NAMES = ('RENDER_API_KEY', 'RENDER_WORKSPACE_ID', 'RENDER_SANDBOX_GROUP_ID', 'RENDER_SANDBOX_IMAGE')
SOURCE_LIMIT = 65536


def configuration():
    return {name: os.environ.get(name, '').strip() for name in NAMES}


def capabilities():
    missing = [name for name, value in configuration().items() if not value]
    return {'ready': not missing, 'backend': 'render', 'message': 'Render sandbox ready.' if not missing else 'Server execution needs Render configuration: ' + ', '.join(missing), 'toolchains': {'C': 'GCC', 'CPP': 'G++', 'PYTHON': 'CPython'}, 'liveInput': True, 'debugging': False}


def validate_program(payload):
    language = payload.get('language')
    if language not in {'C', 'CPP', 'PYTHON'}: raise ValueError('Choose C, C++ or Python.')
    default_entry = 'main.py' if language == 'PYTHON' else 'main.c' if language == 'C' else 'main.cpp'
    entry = payload.get('entryPath', default_entry)
    files = payload.get('files', [{'path': entry, 'contents': payload.get('source', '')}])
    if not isinstance(files, list) or not 1 <= len(files) <= 20: raise ValueError('Use 1–20 source/header files.')
    clean = []; names = set(); size = 0
    extensions = {'py'} if language == 'PYTHON' else {'c', 'h'} if language == 'C' else {'cpp', 'cc', 'cxx', 'h', 'hpp', 'hh', 'hxx'}
    for item in files:
        if not isinstance(item, dict): raise ValueError('Invalid source file.')
        name, contents = item.get('path'), item.get('contents')
        if not isinstance(name, str) or not re.fullmatch(r'(?!/)(?!.*(?:^|/)\.{1,2}(?:/|$))[A-Za-z0-9_][A-Za-z0-9_. -]*(?:/[A-Za-z0-9_][A-Za-z0-9_. -]*){0,5}', name) or len(name) > 180 or not re.search(r'\.[A-Za-z]+$', name) or name.rsplit('.', 1)[-1].lower() not in extensions or name.lower() in names:
            raise ValueError('Use unique relative source/header paths without parent-directory segments.')
        if not isinstance(contents, str) or '\0' in contents: raise ValueError('Source must be UTF-8 text without NUL characters.')
        size += len(contents.encode('utf-8')); names.add(name.lower()); clean.append({'path': name, 'contents': contents})
    if size > SOURCE_LIMIT or not any(item['contents'].strip() for item in clean): raise ValueError('Enter source code, up to 64 KB total.')
    if entry not in [item['path'] for item in clean] or not entry.lower().endswith('.py' if language == 'PYTHON' else '.c' if language == 'C' else ('.cpp', '.cc', '.cxx')): raise ValueError('Choose a valid active source file as the program entry point.')
    active = next(item for item in clean if item['path'] == entry)
    if isinstance(payload.get('source'), str): active['contents'] = payload['source']
    size = sum(len(item['contents'].encode('utf-8')) for item in clean)
    if size > SOURCE_LIMIT: raise ValueError('Maximum 64 KB of source text.')
    options = payload.get('options') or {}
    if not isinstance(options, dict): raise ValueError('Invalid build settings.')
    standard = options.get('standard', 'c17' if language == 'C' else 'c++20')
    standards = {'c11', 'c17', 'c23'} if language == 'C' else {'c++14', 'c++17', 'c++20', 'c++23'}
    if language != 'PYTHON' and standard not in standards: raise ValueError('Unsupported language standard.')
    # Debian GCC 12 calls its experimental C23 mode c2x.
    standard = 'c2x' if standard == 'c23' else standard
    profiles = {'debug': ['-O0', '-g'], 'balanced': ['-O1'], 'release': ['-O2'], 'performance': ['-O3'], 'size': ['-Os']}
    if options.get('profile', 'debug') not in profiles: raise ValueError('Unsupported build profile.')
    flags = ['-std=' + standard, '-Wall', '-Wextra', '-pedantic', '-fmax-errors=20', *profiles[options.get('profile', 'debug')]]
    if options.get('warnings') == 'strict': flags += ['-Wshadow', '-Wconversion', '-Wformat=2']
    if options.get('warningsAsErrors') is True: flags.append('-Werror')
    flags.extend('-I' + directory for directory in sorted({item['path'].rsplit('/', 1)[0] for item in clean if '/' in item['path']}))
    build_mode = options.get('buildMode', 'related')
    if build_mode not in {'related', 'independent'}: raise ValueError('Unsupported build target.')
    if build_mode == 'independent':
        clean = [item for item in clean if item['path'] == entry or item['path'].lower().endswith(('.h', '.hpp', '.hh', '.hxx'))]
    return {'language': language, 'entry': entry, 'files': clean, 'compiler': 'gcc' if language == 'C' else 'g++', 'flags': flags,
            'sources': [item['path'] for item in clean if item['path'].lower().endswith(('.c', '.cpp', '.cc', '.cxx'))], 'run_seconds': 120}


class RenderProvider:
    def __init__(self):
        from render import Render
        config = configuration()
        self.config = config
        self.client = Render(token=config['RENDER_API_KEY'], owner_id=config['RENDER_WORKSPACE_ID'])

    def create(self, name):
        from render.sandbox import NetworkPolicy
        sandbox = self.client.sandboxes.create(name='compiler-' + name[:16], image=self.config['RENDER_SANDBOX_IMAGE'], sandbox_group_id=self.config['RENDER_SANDBOX_GROUP_ID'], plan='1c-2g', timeout_seconds=300, idle_timeout_seconds=300, network_policy=NetworkPolicy(type='deny-all'), env={}, expose_ports=[], wait=False)
        return sandbox.id

    def prepare(self, sandbox_id, program):
        self.client.sandboxes.wait_until_running(sandbox_id, timeout_seconds=60)
        agent = Path(__file__).resolve().parent / 'sandbox' / 'render_sandbox_agent.py'
        self.client.sandboxes.copy_to(sandbox_id, str(agent), '/tmp/compiler-agent.py')
        with tempfile.TemporaryDirectory(prefix='render-program-') as folder:
            source = Path(folder) / 'request.json'
            source.write_text(json.dumps(program), encoding='utf-8')
            self.client.sandboxes.copy_to(sandbox_id, str(source), '/tmp/compiler-request.json')

    def events(self, sandbox_id):
        pending = ''; complete = False
        for event in self.client.sandboxes.exec(sandbox_id, 'python3 -I -u /tmp/compiler-agent.py'):
            if hasattr(event, 'exit_code'):
                complete = True
                if event.exit_code: raise RuntimeError('Sandbox supervisor did not finish.')
                continue
            if getattr(event, 'stream', '') != 'stdout': continue
            pending += event.data
            while '\n' in pending:
                line, pending = pending.split('\n', 1)
                if line.strip(): yield json.loads(line)
            if len(pending) > 100000: raise RuntimeError('Invalid sandbox event stream.')
        if not complete: raise RuntimeError('Sandbox output stream was interrupted.')

    def input(self, sandbox_id, action, text=''):
        payload=json.dumps({'action':action,'text':text},ensure_ascii=False)
        with tempfile.TemporaryDirectory(prefix='render-input-') as folder:
            local=Path(folder)/'input.json';local.write_text(payload,encoding='utf-8')
            self.client.sandboxes.copy_to(sandbox_id,str(local),'/tmp/compiler-input.json')
        script = "import socket;s=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);s.settimeout(3);s.connect('/tmp/compiler-input.sock');s.sendall(open('/tmp/compiler-input.json','rb').read());s.close()"
        command = 'python3 -I -c ' + __import__('shlex').quote(script)
        exit_code = None
        for event in self.client.sandboxes.exec(sandbox_id, command):
            if hasattr(event, 'exit_code'): exit_code = event.exit_code
        if exit_code != 0: raise RuntimeError('Input could not reach the sandbox.')

    def terminate(self, sandbox_id):
        self.client.sandboxes.terminate(sandbox_id)


@dataclass
class Run:
    id: str
    owner: int
    login: str
    program: dict
    provider: object
    created: float = field(default_factory=time.monotonic)
    touched: float = field(default_factory=time.monotonic)
    state: str = 'starting'
    status: str = ''
    reason: str = 'Starting Render sandbox…'
    output: str = ''
    sandbox_id: str = ''
    lease: bool = True
    stopped: bool = False
    exit_code: int | None = None
    lock: object = field(default_factory=threading.RLock)
    input_lock: object = field(default_factory=threading.Lock)


class RunManager:
    def __init__(self, provider_factory=RenderProvider):
        self.runs = {}; self.lock = threading.RLock(); self.provider_factory = provider_factory

    def start(self, owner, login, program):
        now = time.monotonic()
        with self.lock:
            self.runs = {key: run for key, run in self.runs.items() if now-run.created < 600}
            finished=sorted((run for run in self.runs.values() if not run.lease),key=lambda run:run.created)
            for old in finished[:-32]: self.runs.pop(old.id,None)
            if any(run.owner==owner and now-run.created<3 for run in self.runs.values()): raise ValueError('Wait three seconds before starting another cloud run.')
            active = [run for run in self.runs.values() if run.lease and now-run.created < 390]
            if any(run.owner == owner for run in active): raise ValueError('Your previous sandbox is still running or being removed. Stop it or wait briefly.')
            limit = max(1, min(10, int(os.environ.get('RENDER_SANDBOX_MAX_ACTIVE', '2'))))
            if len(active) >= limit: raise ValueError('All cloud compiler slots are busy. Try again shortly.')
            run = Run(secrets.token_urlsafe(24), owner, login, program, self.provider_factory())
            self.runs[run.id] = run
        threading.Thread(target=self._execute, args=(run,), daemon=True, name='render-compiler').start()
        threading.Thread(target=self._watch, args=(run,), daemon=True, name='render-compiler-timeout').start()
        return run

    def _watch(self, run):
        while run.lease and time.monotonic()-run.created < 390:
            if run.state != 'ended' and (time.monotonic()-run.touched > 60 or time.monotonic()-run.created > 210):
                self.stop(run, 'Session expired or execution time limit reached.')
                return
            time.sleep(2)

    def _cleanup(self, run):
        if not run.sandbox_id: return
        for delay in (0, .5, 2):
            if delay: time.sleep(delay)
            try:
                run.provider.terminate(run.sandbox_id)
                run.lease = False
                return
            except Exception:
                log.warning('Render sandbox cleanup pending for compiler run %s', run.id)

    def _execute(self, run):
        try:
            run.sandbox_id = run.provider.create(run.id)
            if run.stopped: return
            run.provider.prepare(run.sandbox_id, run.program)
            if run.stopped: return
            completed = False
            for event in run.provider.events(run.sandbox_id):
                with run.lock:
                    if run.stopped: break
                    kind = event.get('type')
                    if kind == 'output':
                        text = event.get('text', '')
                        if not isinstance(text, str) or len((run.output + text).encode()) > 200000: raise RuntimeError('Output limit reached.')
                        run.output += text
                    elif kind == 'state' and event.get('state') in {'compiling', 'running'}:
                        run.state = event['state']
                    elif kind == 'done':
                        completed = True
                        run.exit_code = event.get('exitCode')
                        run.status = event.get('status') if event.get('status') in {'success', 'compile_error', 'runtime_error', 'runner_error'} else 'runner_error'
                        run.reason = str(event.get('reason', 'Program ended.'))[:300]
            if not completed and not run.stopped: raise RuntimeError('Sandbox stream ended unexpectedly.')
        except Exception as error:
            log.warning('Render compiler operation failed (%s)', type(error).__name__)
            with run.lock:
                if not run.stopped:
                    run.status = 'runner_error'; run.reason = 'Render execution failed. Verify sandbox image/access and try again.'
                    run.output += '\r\n' + run.reason + '\r\n'
        finally:
            self._cleanup(run)
            with run.lock:
                run.state = 'ended'
                if not run.sandbox_id: run.lease = False

    def get(self, run_id, owner, login):
        with self.lock: run = self.runs.get(run_id)
        if run is None or run.owner != owner or run.login != login: raise LookupError('This cloud execution is unavailable in your session.')
        run.touched = time.monotonic()
        return run

    def stop(self, run, reason='Stopped by user.'):
        with run.lock:
            run.stopped = True; run.status = 'stopped'; run.reason = reason
        self._cleanup(run)
        with run.lock: run.state = 'ended'

    def stop_owner(self, owner, login):
        with self.lock: runs = [run for run in self.runs.values() if run.owner == owner and run.login == login and run.lease]
        for run in runs: threading.Thread(target=self.stop, args=(run,), daemon=True).start()


manager = RunManager()


def snapshot(run, after=0):
    with run.lock:
        if type(after) is not int or not 0 <= after <= len(run.output): raise ValueError('Invalid terminal cursor.')
        return {'sessionId': run.id, 'state': run.state, 'status': run.status, 'reason': run.reason, 'terminal': run.output[after:], 'cursor': len(run.output), 'exitCode': run.exit_code, 'backend': 'render'}


@never_cache
@login_required
@require_GET
def status(request):
    return JsonResponse(capabilities())


@never_cache
@login_required
@require_POST
def terminal(request):
    if len(request.body) > 400000: return JsonResponse({'error': 'Request too large.'}, status=413)
    try:
        data = json.loads(request.body)
        if not isinstance(data, dict): raise ValueError('Invalid request.')
        action = data.get('action')
        after=data.get('after',0)
        if type(after) is not int or after<0 or (action=='start' and after!=0): raise ValueError('Invalid terminal cursor.')
        login = hashlib.sha256((request.session.session_key or '').encode()).hexdigest()
        if action == 'start':
            if not capabilities()['ready']: return JsonResponse({'error': capabilities()['message']}, status=503)
            run = manager.start(request.user.pk, login, validate_program(data))
        else:
            run_id = data.get('sessionId')
            if not isinstance(run_id, str): raise ValueError('Choose an active cloud execution.')
            run = manager.get(run_id, request.user.pk, login)
            snapshot(run,after)  # Validate before input/stop can change remote state.
            if action == 'stop': manager.stop(run)
            elif action in {'input', 'eof'}:
                text = data.get('text', '')
                if not isinstance(text, str) or len(text.encode()) > 4095 or '\0' in text: raise ValueError('Input line limit is 4 KB.')
                if run.state != 'running' or run.stopped: raise ValueError('Wait until the program is running before entering input.')
                with run.input_lock: run.provider.input(run.sandbox_id, action, text)
            elif action != 'status': raise ValueError('Unknown cloud execution action.')
        return JsonResponse(snapshot(run, data.get('after', 0)))
    except LookupError as error: return JsonResponse({'error': str(error)}, status=404)
    except (ValueError, TypeError, UnicodeError) as error: return JsonResponse({'error': str(error)}, status=400)
    except Exception:
        return JsonResponse({'error': 'Cloud execution is temporarily unavailable. Retry or stop this run.'}, status=502)


@atexit.register
def cleanup_at_exit():
    # Do not hold shutdown indefinitely. Provider TTL remains the crash-safe bound.
    for run in list(manager.runs.values()):
        if run.lease: threading.Thread(target=manager.stop, args=(run,), daemon=True).start()
