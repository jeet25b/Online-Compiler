"""Fail builds if a required bundled Python runtime file is missing or damaged."""
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parent / 'online-oracle-compiler' / 'vendor' / 'pyodide'
manifest = json.loads((root / 'SOURCE.json').read_text(encoding='utf-8'))
for name, expected in manifest['files'].items():
    source = root / name
    if not source.is_file():
        raise SystemExit(f'Missing Python runtime file: {name}. Include bundled python_stdlib.zip in the deployment.')
    content = source.read_bytes()
    if len(content) != expected['bytes'] or hashlib.sha256(content).hexdigest() != expected['sha256']:
        raise SystemExit(f'Python runtime file failed integrity verification: {name}')
print('Python runtime verified: all pinned files, including the standard library, are complete.')
