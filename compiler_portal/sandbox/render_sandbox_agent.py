"""Runs ONLY inside an ephemeral Render sandbox, never in the web process."""
import codecs
import ctypes
import json
import os
from pathlib import Path
import pty
import resource
import selectors
import signal
import socket
import subprocess
import sys
import termios
import time

SOCKET = '/tmp/compiler-input.sock'
OUTPUT_LIMIT = 200000
output_size = 0


def emit(kind, **data):
    print(json.dumps({'type': kind, **data}, ensure_ascii=True), flush=True)


def child_limits(memory, cpu):
    os.setsid()
    resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
    resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu + 1))
    resource.setrlimit(resource.RLIMIT_FSIZE, (2000000, 2000000))
    resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
    resource.setrlimit(resource.RLIMIT_NPROC, (32, 32))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    os.setgroups([])
    os.setgid(65534)
    os.setuid(65534)
    if ctypes.CDLL(None, use_errno=True).prctl(38, 1, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), "Could not enable no-new-privileges.")


def execute(command, server, seconds, *, interactive=False):
    global output_size
    master, slave = pty.openpty()
    attrs = termios.tcgetattr(slave)
    attrs[3] &= ~termios.ECHO  # The browser line editor echoes input exactly once.
    termios.tcsetattr(slave, termios.TCSANOW, attrs)
    child = subprocess.Popen(command, cwd='/tmp/student-workspace', stdin=slave,
                             stdout=slave, stderr=slave,
                             preexec_fn=lambda: child_limits(512*1024*1024 if not interactive else 256*1024*1024, 20 if not interactive else 10),
                             env={'PATH': '/usr/local/bin:/usr/bin:/bin', 'HOME': '/tmp/student-workspace', 'LANG': 'C.UTF-8', 'TERM': 'xterm', 'PYTHONUNBUFFERED': '1'})
    os.close(slave)
    selector = selectors.DefaultSelector()
    selector.register(master, selectors.EVENT_READ)
    selector.register(server, selectors.EVENT_READ)
    decoder = codecs.getincrementaldecoder('utf-8')(errors='replace')
    deadline = time.monotonic() + seconds
    reason = None
    try:
        while True:
            if time.monotonic() >= deadline:
                reason = 'Time limit reached.'
                break
            for key, _ in selector.select(.1):
                if key.fileobj == server:
                    client, _ = server.accept()
                    with client:
                        client.settimeout(2)
                        data = bytearray()
                        while len(data) <= 200000:
                            chunk = client.recv(200000 - len(data) + 1)
                            if not chunk: break
                            data.extend(chunk)
                        if len(data) > 200000: continue
                        message = json.loads(data)
                        if interactive:
                            if message.get('action') == 'eof': os.write(master, b'\x04')
                            elif message.get('action') == 'input': os.write(master, message.get('text', '').encode('utf-8'))
                else:
                    try: chunk = os.read(master, 4096)
                    except OSError: chunk = b''
                    if not chunk:
                        return child.wait(timeout=2), None
                    output_size += len(chunk)
                    if output_size > OUTPUT_LIMIT:
                        reason = 'Output limit reached (200 KB).'
                        break
                    emit('output', text=decoder.decode(chunk))
            if reason: break
        return 124, reason
    finally:
        # Descendants must not survive a completed main process.
        try: os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError: pass
        child.wait(timeout=5)
        selector.close()
        os.close(master)


def main():
    if os.geteuid() != 0:
        raise RuntimeError('The runner image must start its trusted supervisor as root.')
    request = json.loads(Path('/tmp/compiler-request.json').read_text())
    directory = Path('/tmp/student-workspace')
    directory.mkdir(mode=0o700)
    os.chown(directory, 65534, 65534)
    for file in request['files']:
        path = directory / file['path']
        path.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
        path.write_text(file['contents'], encoding='utf-8')
        os.chmod(path, 0o644)
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(SOCKET)
    os.chmod(SOCKET, 0o600)
    server.listen(4)
    try:
        if request['language'] != 'PYTHON':
            emit('state', state='compiling')
            command = [request['compiler'], *request['flags'], *request['sources'], '-o', '/tmp/student-workspace/program']
            code, reason = execute(command, server, 25)
            if code:
                emit('done', exitCode=code, status='compile_error', reason=reason or 'Compilation failed.')
                return
            command = ['/tmp/student-workspace/program']
        else:
            command = ['/usr/local/bin/python3', '-u', request['entry']]
        emit('state', state='running')
        code, reason = execute(command, server, request['run_seconds'], interactive=True)
        emit('done', exitCode=code, status='success' if code == 0 else 'runtime_error', reason=reason or ('Program finished.' if code == 0 else 'Program exited with an error.'))
    finally:
        server.close()


if __name__ == '__main__':
    try: main()
    except Exception:
        emit('done', exitCode=1, status='runner_error', reason='Sandbox supervisor failed. Verify the runner image and retry.')

